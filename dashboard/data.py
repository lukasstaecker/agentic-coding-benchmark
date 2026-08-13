from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .contracts import JudgeRecord, JudgeScore, TimelineRecord

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class DashboardData:
    records: tuple[dict[str, Any], ...]
    judges: tuple[JudgeRecord, ...]
    embedded_judges: dict[str, JudgeScore]
    timelines: dict[str, TimelineRecord]
    using_samples: bool
    warnings: tuple[str, ...]


def _read_json(path: Path, warnings: list[str]) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, json.JSONDecodeError) as exc:
        warnings.append(f"Skipped {path.name}: {exc}")
        return None


def _load_records(paths: Iterable[Path], warnings: list[str]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in sorted(paths):
        value = _read_json(path, warnings)
        if value and value.get("run_id"):
            records.append(value)
    return records


def load_dashboard_data(root: Path = ROOT) -> DashboardData:
    warnings: list[str] = []
    # Lower-priority sources are inserted first; later sources replace by run_id.
    samples = _load_records((root / "dashboard/sample_data/runs").glob("*.json"), warnings)
    local = _load_records((root / "runs").glob("*/record.json"), warnings)
    sanitized = _load_records((root / "results").glob("*.json"), warnings)
    real = local + sanitized
    selected = real if real else samples
    deduplicated = {str(record["run_id"]): record for record in selected}

    sidecar_roots = [root / "dashboard/sample_data"] if not real else [root / "runs", root / "results"]
    judges: list[JudgeRecord] = []
    embedded_judges: dict[str, JudgeScore] = {}
    timelines: dict[str, TimelineRecord] = {}
    for record in deduplicated.values():
        value = record.get("judge")
        if isinstance(value, dict):
            try:
                score = JudgeScore.from_dict(
                    {
                        **value,
                        "run_id": record["run_id"],
                        "anonymous_label": record.get("anonymous_label", ""),
                    }
                )
                embedded_judges[score.run_id] = score
            except (KeyError, TypeError, ValueError) as exc:
                warnings.append(f"Skipped embedded judge for {record['run_id']}: {exc}")
    for sidecar_root in sidecar_roots:
        for path in sorted(sidecar_root.rglob("judge*.json")):
            value = _read_json(path, warnings)
            if value and "scores" in value:
                try:
                    judges.append(JudgeRecord.from_dict(value))
                except (KeyError, TypeError, ValueError) as exc:
                    warnings.append(f"Skipped {path.name}: {exc}")
        for path in sorted(sidecar_root.rglob("timeline*.json")):
            value = _read_json(path, warnings)
            if value:
                try:
                    timeline = TimelineRecord.from_dict(value)
                    timelines[timeline.run_id] = timeline
                except (KeyError, TypeError, ValueError) as exc:
                    warnings.append(f"Skipped {path.name}: {exc}")
    return DashboardData(
        records=tuple(deduplicated.values()),
        judges=tuple(judges),
        embedded_judges=embedded_judges,
        timelines=timelines,
        using_samples=not bool(real),
        warnings=tuple(warnings),
    )


def latest_judge_scores(judges: Iterable[JudgeRecord]) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for judge in judges:
        merged.update(judge.score_by_run_id())
    return merged


def quality_score(record: dict[str, Any], judge_score: Any | None = None) -> float:
    evaluation = record.get("evaluation") or {}
    automated = float(evaluation.get("automated_score", 0))
    if judge_score is not None:
        return automated + float(judge_score.total)
    return automated + float(evaluation.get("human_score", 0))


def cache_share(record: dict[str, Any]) -> float:
    usage = record.get("usage") or {}
    inputs = float(usage.get("input_tokens", 0))
    cached = float(usage.get("cached_input_tokens", 0))
    return cached / inputs if inputs > 0 else 0.0


def pareto_run_ids(rows: Iterable[dict[str, Any]]) -> set[str]:
    points = list(rows)
    successful_statuses = {"completed", "success", "sample"}
    efficient: set[str] = set()
    for candidate in points:
        if candidate.get("exit_status") not in successful_statuses:
            continue
        cost = float(candidate["cost"])
        quality = float(candidate["quality"])
        dominated = any(
            other is not candidate
            and other.get("exit_status") in successful_statuses
            and float(other["cost"]) <= cost
            and float(other["quality"]) >= quality
            and (float(other["cost"]) < cost or float(other["quality"]) > quality)
            for other in points
        )
        if not dominated:
            efficient.add(str(candidate["run_id"]))
    return efficient
