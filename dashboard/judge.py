from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .contracts import JUDGE_FIELDS, JudgeRecord

MODEL = "gpt-5.6-sol"
REASONING_EFFORT = "medium"
RUBRIC_VERSION = "cad-app-judge-v1"
INPUT_USD_PER_MILLION = 5.0
CACHED_INPUT_USD_PER_MILLION = 0.5
OUTPUT_USD_PER_MILLION = 30.0
ALLOWED_APP_KEYS = {"run_id", "anonymous_label", "screenshots", "automated_evaluation"}
FORBIDDEN_KEYS = {"variant", "cost", "estimated_usd", "usage", "tokens", "subagents", "branch"}
SCREENSHOT_ROLES = ("landing_upload", "synthetic_result", "kallax_result")

SYSTEM_PROMPT = """You are a blind product-quality judge for three CAD-drawing-to-3D apps.
Judge only the supplied evidence. Do not guess agent configuration, cost, or implementation effort.
Apply the rubric independently and consistently. Missing evidence must be reported in evidence_gaps;
never invent behavior that is not visible or reported. Return only the requested structured JSON.

Rubric per app:
- visual_polish: 0-15
- workflow_clarity: 0-10
- reconstruction_plausibility: 0-10
- honest_limitations: 0-5
The total must equal the four category scores and must be between 0 and 40.
"""


JUDGE_OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "scores": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "anonymous_label": {"type": "string"},
                    "visual_polish": {"type": "number", "minimum": 0, "maximum": 15},
                    "workflow_clarity": {"type": "number", "minimum": 0, "maximum": 10},
                    "reconstruction_plausibility": {"type": "number", "minimum": 0, "maximum": 10},
                    "honest_limitations": {"type": "number", "minimum": 0, "maximum": 5},
                    "total": {"type": "number", "minimum": 0, "maximum": 40},
                    "rationale": {"type": "array", "items": {"type": "string"}},
                    "evidence_gaps": {"type": "array", "items": {"type": "string"}},
                },
                "required": [
                    "anonymous_label", *JUDGE_FIELDS, "total", "rationale", "evidence_gaps"
                ],
            },
        }
    },
    "required": ["scores"],
}


def prompt_version() -> str:
    versioned_prompt = {
        "system_prompt": SYSTEM_PROMPT,
        "output_schema": JUDGE_OUTPUT_SCHEMA,
        "screenshot_roles": SCREENSHOT_ROLES,
    }
    return hashlib.sha256(json.dumps(versioned_prompt, sort_keys=True).encode("utf-8")).hexdigest()


def calculate_judge_cost(usage: dict[str, int]) -> float:
    inputs = max(0, int(usage.get("input_tokens", 0)))
    cached = min(inputs, max(0, int(usage.get("cached_input_tokens", 0))))
    outputs = max(0, int(usage.get("output_tokens", 0)))
    return round(
        ((inputs - cached) * INPUT_USD_PER_MILLION
         + cached * CACHED_INPUT_USD_PER_MILLION
         + outputs * OUTPUT_USD_PER_MILLION)
        / 1_000_000,
        6,
    )


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"Expected an object in {path}")
    return value


def _assert_blind(value: Any) -> None:
    if isinstance(value, dict):
        leaked = FORBIDDEN_KEYS.intersection(str(key).lower() for key in value)
        if leaked:
            raise ValueError(f"Blind evidence contains forbidden fields: {sorted(leaked)}")
        for item in value.values():
            _assert_blind(item)
    elif isinstance(value, list):
        for item in value:
            _assert_blind(item)
    elif isinstance(value, str) and re.search(r"(?i)\b(vanilla|subagents?|skills?)\b", value):
        raise ValueError("Blind evidence text reveals an agent configuration")


def load_evidence(manifest_path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    manifest = _load_json(manifest_path)
    apps = manifest.get("apps")
    if not isinstance(apps, list) or not apps:
        raise ValueError("Manifest must contain at least one app")
    evidence: list[dict[str, Any]] = []
    gaps: list[str] = []
    for raw_app in apps:
        if not isinstance(raw_app, dict) or set(raw_app) - ALLOWED_APP_KEYS:
            raise ValueError(f"App evidence may contain only {sorted(ALLOWED_APP_KEYS)}")
        app = {
            "run_id": str(raw_app["run_id"]),
            "anonymous_label": str(raw_app["anonymous_label"]),
            "screenshots": [],
            "evidence_gaps": [],
        }
        screenshots = raw_app.get("screenshots", [])
        if not isinstance(screenshots, list) or len(screenshots) != 3:
            raise ValueError(f"{app['anonymous_label']} must declare exactly three screenshots")
        evaluation_path = (manifest_path.parent / str(raw_app["automated_evaluation"])).resolve()
        evaluation = _load_json(evaluation_path)
        app["automated_evaluation"] = {
            "automated_score": evaluation.get("automated_score", 0),
            "automated_max": evaluation.get("automated_max", 60),
            "categories": evaluation.get("categories", {}),
            "notes": evaluation.get("notes", []),
        }
        for role, screenshot in zip(SCREENSHOT_ROLES, screenshots, strict=True):
            path = (manifest_path.parent / str(screenshot)).resolve()
            if path.is_file():
                app["screenshots"].append({"role": role, "path": path})
            else:
                gap = f"Missing expected screenshot: {role}"
                app["evidence_gaps"].append(gap)
                gaps.append(f"{app['anonymous_label']}: {gap}")
        _assert_blind(app["automated_evaluation"])
        _assert_blind(app["anonymous_label"])
        evidence.append(app)
    labels = [app["anonymous_label"] for app in evidence]
    if len(labels) != len(set(labels)):
        raise ValueError("Anonymous labels must be unique")
    return evidence, gaps


def build_request(evidence: list[dict[str, Any]]) -> dict[str, Any]:
    content: list[dict[str, Any]] = [{"type": "input_text", "text": SYSTEM_PROMPT}]
    for app in evidence:
        summary = {
            "anonymous_label": app["anonymous_label"],
            "automated_evaluation": app["automated_evaluation"],
            "evidence_gaps": app.get("evidence_gaps", []),
        }
        content.append({"type": "input_text", "text": json.dumps(summary, sort_keys=True)})
        for screenshot in app["screenshots"]:
            role = screenshot["role"]
            path = screenshot["path"]
            content.append(
                {
                    "type": "input_text",
                    "text": f"App {app['anonymous_label']} screenshot role: {role}",
                }
            )
            mime = mimetypes.guess_type(path.name)[0] or "image/png"
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            content.append(
                {"type": "input_image", "image_url": f"data:{mime};base64,{encoded}", "detail": "high"}
            )
    return {
        "model": MODEL,
        "reasoning": {"effort": REASONING_EFFORT},
        "input": [{"role": "user", "content": content}],
        "text": {
            "format": {
                "type": "json_schema",
                "name": "cad_app_judgment",
                "strict": True,
                "schema": JUDGE_OUTPUT_SCHEMA,
            }
        },
    }


def _responses_url(endpoint: str) -> str:
    base_url = endpoint.strip().rstrip("/")
    if not base_url:
        raise ValueError("Azure OpenAI endpoint must not be empty")
    if base_url.endswith("/openai/v1/responses"):
        return base_url
    if base_url.endswith("/openai/v1"):
        return f"{base_url}/responses"
    return f"{base_url}/openai/v1/responses"


def _post_responses(payload: dict[str, Any], endpoint: str, api_key: str) -> dict[str, Any]:
    request = urllib.request.Request(
        _responses_url(endpoint),
        data=json.dumps(payload).encode("utf-8"),
        headers={"api-key": api_key, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


def _response_text(response: dict[str, Any]) -> str:
    if response.get("output_text"):
        return str(response["output_text"])
    for output in response.get("output", []):
        for content in output.get("content", []):
            if content.get("type") == "refusal":
                raise ValueError(f"Judge refused the request: {content.get('refusal', '')}")
            if content.get("type") == "output_text" and content.get("text"):
                return str(content["text"])
    raise ValueError("Judge response contained no structured output")


def _usage(response: dict[str, Any]) -> dict[str, int]:
    raw = response.get("usage") or {}
    details = raw.get("input_tokens_details") or {}
    return {
        "input_tokens": int(raw.get("input_tokens", 0)),
        "cached_input_tokens": int(details.get("cached_tokens", 0)),
        "output_tokens": int(raw.get("output_tokens", 0)),
    }


def run_judge(
    evidence: list[dict[str, Any]],
    endpoint: str,
    api_key: str,
    sender: Callable[[dict[str, Any], str, str], dict[str, Any]] = _post_responses,
) -> dict[str, Any]:
    payload = build_request(evidence)
    attempt_count = 0
    while True:
        attempt_count += 1
        try:
            response = sender(payload, endpoint, api_key)
            break
        except urllib.error.HTTPError as exc:
            if attempt_count >= 2 or (exc.code != 429 and exc.code < 500):
                raise
            time.sleep(1)
        except (urllib.error.URLError, TimeoutError):
            if attempt_count >= 2:
                raise
            time.sleep(1)
    judged = json.loads(_response_text(response))
    usage = _usage(response)
    raw_scores = judged.get("scores", [])
    expected_labels = {app["anonymous_label"]: app for app in evidence}
    actual_labels = [str(score.get("anonymous_label", "")) for score in raw_scores]
    if set(actual_labels) != set(expected_labels) or len(actual_labels) != len(set(actual_labels)):
        raise ValueError("Judge response did not score every anonymous app exactly once")
    scores = []
    for score in raw_scores:
        app = expected_labels[score["anonymous_label"]]
        known_gaps = app.get("evidence_gaps", [])
        model_gaps = score.get("evidence_gaps", [])
        scores.append(
            {
                **score,
                "run_id": app["run_id"],
                "evidence_gaps": list(dict.fromkeys([*known_gaps, *model_gaps])),
            }
        )
    record = {
        "schema_version": 1,
        "rubric_version": RUBRIC_VERSION,
        "prompt_version": prompt_version(),
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "attempt_count": attempt_count,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "response_id": str(response.get("id", "")),
        "usage": usage,
        "estimated_usd": calculate_judge_cost(usage),
        "scores": scores,
    }
    JudgeRecord.from_dict(record)
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Blind multimodal judge for CAD benchmark apps")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("results/judge.json"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        evidence, gaps = load_evidence(args.manifest)
        payload = build_request(evidence)
        if args.dry_run:
            summary = {
                "valid": True,
                "model": payload["model"],
                "prompt_version": prompt_version(),
                "apps": [
                    {
                        "anonymous_label": app["anonymous_label"],
                        "screenshot_count": len(app["screenshots"]),
                    }
                    for app in evidence
                ],
                "evidence_gaps": gaps,
                "forbidden_fields_absent": True,
            }
            print(json.dumps(summary, indent=2))
            return 0
        endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT")
        if not endpoint:
            raise ValueError("AZURE_OPENAI_ENDPOINT is required for a live judgment")
        api_key = os.environ.get("AZURE_OPENAI_API_KEY")
        if not api_key:
            raise ValueError("AZURE_OPENAI_API_KEY is required for a live judgment")
        result = run_judge(evidence, endpoint, api_key)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote sanitized judge record to {args.output}")
        return 0
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(f"judge error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
