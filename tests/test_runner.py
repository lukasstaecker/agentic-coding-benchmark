import time
from pathlib import Path

import pytest

from benchmark.models import RunSpec
from benchmark.pricing import Pricing
from benchmark.runner import _connection_warning, run_spec


def _spec(tmp_path: Path, *, timeout_minutes: float = 1) -> RunSpec:
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Do the task", encoding="utf-8")
    starter = tmp_path / "starter"
    starter.mkdir()
    (starter / "README.md").write_text("starter", encoding="utf-8")
    overlay = tmp_path / "overlay"
    overlay.mkdir()
    return RunSpec(
        task_id="task",
        variant="vanilla",
        model="test-model",
        reasoning_effort="medium",
        timeout_minutes=timeout_minutes,
        task_prompt=prompt,
        starter_snapshot=starter,
        overlay=overlay,
        results_dir=tmp_path / "runs",
    )


def test_run_spec_records_missing_codex_binary(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("CODEX_BIN", str(tmp_path / "missing-codex"))

    record = run_spec(_spec(tmp_path), Pricing(1, 1, 1, 1))

    assert record.exit_status == "failed"
    assert record.codex_version == "unavailable"
    assert record.warnings
    assert "Could not start Codex" in record.warnings[0]
    assert Path(record.artifact_paths["events"]).exists()
    assert (tmp_path / "runs" / record.run_id / "record.json").exists()


def test_run_spec_captures_successful_jsonl_run(tmp_path: Path, monkeypatch) -> None:
    codex = tmp_path / "fake-codex"
    codex.write_text(
        """#!/bin/sh
if [ "$1" = "--version" ]; then
    echo "codex-test 1.0"
    exit 0
fi
echo '{"type":"thread.started","thread_id":"root"}'
echo '{"type":"item.completed","item":{"type":"command_execution"}}'
echo '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":2}}'
""",
        encoding="utf-8",
    )
    codex.chmod(0o755)
    monkeypatch.setenv("CODEX_BIN", str(codex))

    record = run_spec(_spec(tmp_path), Pricing(1, 1, 1, 1))

    assert record.exit_status == "completed"
    assert record.codex_version == "codex-test 1.0"
    assert record.root_thread_id == "root"
    assert record.usage.input_tokens == 10
    assert record.command_count == 1
    assert record.estimated_usd == 0.000012


def test_run_spec_records_nonzero_exit_and_stderr(tmp_path: Path, monkeypatch) -> None:
    codex = tmp_path / "failing-codex"
    codex.write_text(
        """#!/bin/sh
if [ "$1" = "--version" ]; then
    echo "codex-test 1.0"
    exit 0
fi
echo "simulated failure" >&2
exit 7
""",
        encoding="utf-8",
    )
    codex.chmod(0o755)
    monkeypatch.setenv("CODEX_BIN", str(codex))

    record = run_spec(_spec(tmp_path), Pricing(1, 1, 1, 1))
    run_dir = tmp_path / "runs" / record.run_id

    assert record.exit_status == "failed"
    assert record.warnings == [
        "Codex exited with status 7",
        "Missing root thread ID",
        "Missing turn.completed event",
    ]
    assert (run_dir / "stderr.txt").read_text(encoding="utf-8") == (
        "simulated failure\n"
    )
    assert (run_dir / "record.json").exists()


def test_run_spec_times_out_and_stops_process_group(
    tmp_path: Path, monkeypatch
) -> None:
    codex = tmp_path / "slow-codex"
    codex.write_text(
        """#!/bin/sh
if [ "$1" = "--version" ]; then
    echo "codex-test 1.0"
    exit 0
fi
sleep 30 &
wait
""",
        encoding="utf-8",
    )
    codex.chmod(0o755)
    monkeypatch.setenv("CODEX_BIN", str(codex))

    started = time.monotonic()
    record = run_spec(_spec(tmp_path, timeout_minutes=0.01), Pricing(1, 1, 1, 1))

    assert record.exit_status == "timeout"
    assert "Run exceeded 0.01 minutes" in record.warnings
    assert time.monotonic() - started < 5
    assert (tmp_path / "runs" / record.run_id / "record.json").exists()


def test_run_spec_warns_when_version_probe_fails(tmp_path: Path, monkeypatch) -> None:
    codex = tmp_path / "versionless-codex"
    codex.write_text(
        """#!/bin/sh
if [ "$1" = "--version" ]; then
    exit 2
fi
echo '{"type":"thread.started","thread_id":"root"}'
echo '{"type":"turn.completed","usage":{"input_tokens":1}}'
""",
        encoding="utf-8",
    )
    codex.chmod(0o755)
    monkeypatch.setenv("CODEX_BIN", str(codex))

    record = run_spec(_spec(tmp_path), Pricing(1, 1, 1, 1))

    assert record.exit_status == "completed"
    assert record.codex_version == "unavailable"
    assert record.warnings == ["Could not determine Codex version"]


@pytest.mark.parametrize(
    ("stderr", "category"),
    [
        ("Authentication failed: invalid API key", "authentication"),
        ("HTTP 403 Forbidden", "authorization"),
        ("Status 429: rate limit exceeded", "rate limit"),
        ("Model not found", "model availability"),
        ("Temporary failure in name resolution", "network"),
        ("SSL error during TLS handshake", "TLS"),
        ("HTTP 503 service unavailable", "service"),
    ],
)
def test_connection_warning_classifies_common_failures(
    stderr: str, category: str
) -> None:
    assert _connection_warning(stderr) == (
        f"Possible model connection failure ({category})"
    )


def test_connection_warning_ignores_unrelated_application_errors() -> None:
    assert _connection_warning("generated application test failed") is None


def test_run_spec_records_model_connection_failure(tmp_path: Path, monkeypatch) -> None:
    codex = tmp_path / "offline-codex"
    codex.write_text(
        """#!/bin/sh
if [ "$1" = "--version" ]; then
    echo "codex-test 1.0"
    exit 0
fi
echo "Temporary failure in name resolution" >&2
exit 1
""",
        encoding="utf-8",
    )
    codex.chmod(0o755)
    monkeypatch.setenv("CODEX_BIN", str(codex))

    record = run_spec(_spec(tmp_path), Pricing(1, 1, 1, 1))

    assert record.exit_status == "failed"
    assert "Possible model connection failure (network)" in record.warnings
    assert record.usage.input_tokens == 0
