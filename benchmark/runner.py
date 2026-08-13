from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .events import parse_jsonl
from .models import RunRecord, RunSpec
from .pricing import Pricing, estimate_cost
from .workspace import prepare_workspace


def _codex_version(binary: str) -> str:
    result = subprocess.run(
        [binary, "--version"], capture_output=True, text=True, check=False
    )
    return (result.stdout or result.stderr).strip()


def run_spec(spec: RunSpec, pricing: Pricing) -> RunRecord:
    run_id = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{spec.variant}-{uuid.uuid4().hex[:6]}"
    run_dir = spec.results_dir / run_id
    workspace = prepare_workspace(spec, run_dir / "workspace")
    prompt = spec.task_prompt.read_text(encoding="utf-8")
    if spec.prompt_prefix:
        prompt = f"{spec.prompt_prefix}\n\n{prompt}"

    codex = os.environ.get("CODEX_BIN", "codex")
    command = [
        codex,
        "exec",
        "--json",
        "--ignore-user-config",
        "--ignore-rules",
        "--sandbox",
        "workspace-write",
        "--approve-for-me",
        "--disable",
        "fast_mode",
        "-m",
        spec.model,
        "-c",
        f'model_reasoning_effort="{spec.reasoning_effort}"',
        "-c",
        f"skills.include_instructions={'true' if spec.skills else 'false'}",
        "--enable" if spec.multi_agent else "--disable",
        "multi_agent",
        "-C",
        str(workspace),
        prompt,
    ]

    run_dir.mkdir(parents=True, exist_ok=True)
    events_path = run_dir / "events.jsonl"
    started = datetime.now(timezone.utc)
    clock = time.monotonic()
    status = "failed"
    warnings: list[str] = []
    try:
        with events_path.open("w", encoding="utf-8") as events_file:
            process = subprocess.run(
                command,
                stdout=events_file,
                stderr=subprocess.PIPE,
                text=True,
                timeout=spec.timeout_minutes * 60,
                check=False,
            )
        status = "completed" if process.returncode == 0 else "failed"
        if process.stderr:
            (run_dir / "stderr.txt").write_text(process.stderr, encoding="utf-8")
    except subprocess.TimeoutExpired:
        status = "timeout"
        warnings.append(f"Run exceeded {spec.timeout_minutes} minutes")

    duration = time.monotonic() - clock
    with events_path.open(encoding="utf-8") as handle:
        parsed = parse_jsonl(handle)
    warnings.extend(parsed.warnings)
    record = RunRecord(
        run_id=run_id,
        anonymous_label="unassigned",
        variant=spec.variant,
        codex_version=_codex_version(codex),
        model=spec.model,
        reasoning_effort=spec.reasoning_effort,
        start_time=started.isoformat(),
        duration_seconds=round(duration, 3),
        exit_status=status,
        root_thread_id=parsed.root_thread_id,
        child_thread_ids=sorted(parsed.child_thread_ids),
        usage=parsed.usage,
        estimated_usd=estimate_cost(parsed.usage, pricing),
        command_count=parsed.command_count,
        file_change_count=parsed.file_change_count,
        subagent_count=len(parsed.child_thread_ids),
        artifact_paths={
            "workspace": str(workspace),
            "events": str(events_path),
        },
        warnings=warnings,
    )
    (run_dir / "record.json").write_text(
        json.dumps(record.to_dict(), indent=2), encoding="utf-8"
    )
    return record
