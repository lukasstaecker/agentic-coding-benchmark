from __future__ import annotations

import json
import os
import signal
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .events import aggregate_thread_usage, load_thread_usages, parse_jsonl
from .models import RunRecord, RunSpec
from .pricing import Pricing, estimate_cost
from .workspace import prepare_workspace

CONNECTION_ERROR_PATTERNS = {
    "authentication": (
        "authentication failed",
        "invalid api key",
        "incorrect api key",
        "unauthorized",
        "status 401",
        "http 401",
    ),
    "authorization": (
        "permission denied",
        "forbidden",
        "status 403",
        "http 403",
    ),
    "rate limit": (
        "rate limit",
        "too many requests",
        "status 429",
        "http 429",
    ),
    "model availability": (
        "model not found",
        "does not exist or you do not have access",
        "unsupported model",
    ),
    "network": (
        "connection refused",
        "connection reset",
        "connection timed out",
        "failed to connect",
        "network is unreachable",
        "name or service not known",
        "name resolution",
        "nodename nor servname provided",
        "temporary failure in name resolution",
    ),
    "TLS": (
        "certificate verify failed",
        "certificate error",
        "tls handshake",
        "ssl error",
    ),
    "service": (
        "service unavailable",
        "bad gateway",
        "gateway timeout",
        "status 502",
        "status 503",
        "status 504",
        "http 502",
        "http 503",
        "http 504",
    ),
}
PROCESS_TERMINATION_GRACE_SECONDS = 1.0


def _connection_warning(stderr: str) -> str | None:
    """Classify common pre-run connection failures from Codex stderr."""
    normalized = stderr.casefold()
    for category, patterns in CONNECTION_ERROR_PATTERNS.items():
        if any(pattern in normalized for pattern in patterns):
            return f"Possible model connection failure ({category})"
    return None


def _codex_version(binary: str) -> str:
    try:
        result = subprocess.run(
            [binary, "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unavailable"
    if result.returncode != 0:
        return "unavailable"
    return (result.stdout or result.stderr).strip() or "unavailable"


def _stop_process_group(process: subprocess.Popen[str]) -> None:
    """Stop the runner and any commands it spawned."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return

    deadline = time.monotonic() + PROCESS_TERMINATION_GRACE_SECONDS
    while time.monotonic() < deadline:
        try:
            os.killpg(process.pid, 0)
        except ProcessLookupError:
            break
        except PermissionError:
            pass
        time.sleep(0.05)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (PermissionError, ProcessLookupError):
            pass

    try:
        process.wait(timeout=PROCESS_TERMINATION_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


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
    stderr = ""
    with events_path.open("w", encoding="utf-8") as events_file:
        try:
            process = subprocess.Popen(
                command,
                stdout=events_file,
                stderr=subprocess.PIPE,
                text=True,
                start_new_session=True,
            )
            _, stderr = process.communicate(timeout=spec.timeout_minutes * 60)
            status = "completed" if process.returncode == 0 else "failed"
            if process.returncode < 0:
                warnings.append(f"Codex terminated by signal {-process.returncode}")
            elif process.returncode != 0:
                warnings.append(f"Codex exited with status {process.returncode}")
        except subprocess.TimeoutExpired:
            status = "timeout"
            warnings.append(f"Run exceeded {spec.timeout_minutes} minutes")
            _stop_process_group(process)
            try:
                _, stderr = process.communicate(
                    timeout=PROCESS_TERMINATION_GRACE_SECONDS
                )
            except subprocess.TimeoutExpired as error:
                warnings.append("Timed out while draining Codex stderr")
                stderr = error.stderr or ""
                if isinstance(stderr, bytes):
                    stderr = stderr.decode(errors="replace")
                if process.stderr:
                    process.stderr.close()
        except OSError as error:
            warnings.append(f"Could not start Codex: {error}")

    if stderr:
        (run_dir / "stderr.txt").write_text(stderr, encoding="utf-8")
        connection_warning = _connection_warning(stderr)
        if connection_warning:
            warnings.append(connection_warning)

    duration = time.monotonic() - clock
    with events_path.open(encoding="utf-8") as handle:
        parsed = parse_jsonl(handle)
    warnings.extend(parsed.warnings)
    if parsed.turn_failed and status != "timeout":
        status = "failed"
    if not parsed.usage_valid and status != "timeout":
        status = "failed"
    for error_message in parsed.error_messages:
        connection_warning = _connection_warning(error_message)
        if connection_warning and connection_warning not in warnings:
            warnings.append(connection_warning)
    codex_home = Path(
        os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))
    ).expanduser()
    child_usages, all_child_ids, child_warnings = load_thread_usages(
        codex_home,
        parsed.child_thread_ids,
        usage_optional_ids=parsed.thread_usages.keys(),
    )
    warnings.extend(child_warnings)
    external_usages = {
        thread_id: child_usage
        for thread_id, child_usage in child_usages.items()
        if thread_id not in parsed.thread_usages
    }
    missing_child_usage = all_child_ids - set(parsed.thread_usages) - set(child_usages)
    if missing_child_usage and status != "timeout":
        status = "failed"
    usage = parsed.usage + aggregate_thread_usage(external_usages)
    all_child_ids.update(parsed.child_thread_ids)
    codex_version = _codex_version(codex)
    if codex_version == "unavailable":
        warnings.append("Could not determine Codex version")
    record = RunRecord(
        run_id=run_id,
        anonymous_label="unassigned",
        variant=spec.variant,
        codex_version=codex_version,
        model=spec.model,
        reasoning_effort=spec.reasoning_effort,
        start_time=started.isoformat(),
        duration_seconds=round(duration, 3),
        exit_status=status,
        root_thread_id=parsed.root_thread_id,
        child_thread_ids=sorted(all_child_ids),
        usage=usage,
        estimated_usd=estimate_cost(usage, pricing),
        command_count=parsed.command_count,
        file_change_count=parsed.file_change_count,
        subagent_count=len(all_child_ids),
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
