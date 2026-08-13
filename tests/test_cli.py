import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmark import cli


def _config(tmp_path: Path) -> Path:
    (tmp_path / "prompt.md").write_text("Task", encoding="utf-8")
    (tmp_path / "starter").mkdir()
    for overlay in ("vanilla", "skills", "subagents"):
        (tmp_path / overlay).mkdir()
    config = {
        "task_id": "test-task",
        "task_prompt": "prompt.md",
        "starter_snapshot": "starter",
        "results_dir": "runs",
        "model": "test-model",
        "reasoning_effort": "medium",
        "timeout_minutes": 1,
        "pricing": {
            "per_million_tokens": {
                "input": 1,
                "cached_input": 1,
                "cache_write_input": 1,
                "output": 1,
            }
        },
        "variants": {
            "vanilla": {"overlay": "vanilla"},
            "skills": {"overlay": "skills"},
            "subagents": {"overlay": "subagents"},
        },
    }
    path = tmp_path / "benchmark.yaml"
    path.write_text(json.dumps(config), encoding="utf-8")
    return path


def test_prepare_rejects_unknown_variant(tmp_path: Path) -> None:
    config = _config(tmp_path)

    with pytest.raises(ValueError, match="Unknown variant"):
        cli.main(["--config", str(config), "prepare", "--variant", "unknown"])


def test_prepare_requires_force_for_existing_destination(tmp_path: Path) -> None:
    config = _config(tmp_path)
    destination = tmp_path / "workspace"
    args = [
        "--config",
        str(config),
        "prepare",
        "--variant",
        "vanilla",
        "--destination",
        str(destination),
    ]

    assert cli.main(args) == 0
    with pytest.raises(FileExistsError, match="Workspace already exists"):
        cli.main(args)
    assert cli.main([*args, "--force"]) == 0


@pytest.mark.parametrize(
    ("status", "expected"), [("completed", 0), ("failed", 1), ("timeout", 1)]
)
def test_run_returns_status_code(
    tmp_path: Path, monkeypatch, status: str, expected: int
) -> None:
    config = _config(tmp_path)
    record = SimpleNamespace(exit_status=status, to_dict=lambda: {"status": status})
    monkeypatch.setattr(cli, "run_spec", lambda spec, pricing: record)

    result = cli.main(["--config", str(config), "run", "--variant", "vanilla"])

    assert result == expected


def test_run_all_continues_after_failed_record(tmp_path: Path, monkeypatch) -> None:
    config = _config(tmp_path)
    called = []

    def fake_run(spec, pricing):
        called.append(spec.variant)
        status = "failed" if spec.variant == "skills" else "completed"
        return SimpleNamespace(
            exit_status=status,
            to_dict=lambda: {"variant": spec.variant, "status": status},
        )

    monkeypatch.setattr(cli, "run_spec", fake_run)

    result = cli.main(["--config", str(config), "run-all"])

    assert result == 1
    assert called == ["vanilla", "skills", "subagents"]


def test_summarize_handles_zero_and_multiple_records(tmp_path: Path, capsys) -> None:
    config = _config(tmp_path)

    assert cli.main(["--config", str(config), "summarize"]) == 0
    assert json.loads(capsys.readouterr().out) == []

    for run_id, status in (("run-b", "failed"), ("run-a", "completed")):
        run_dir = tmp_path / "runs" / run_id
        run_dir.mkdir(parents=True)
        (run_dir / "record.json").write_text(
            json.dumps({"run_id": run_id, "status": status}), encoding="utf-8"
        )

    assert cli.main(["--config", str(config), "summarize"]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {"run_id": "run-a", "status": "completed"},
        {"run_id": "run-b", "status": "failed"},
    ]


def test_summarize_skips_invalid_records_and_returns_failure(
    tmp_path: Path, capsys
) -> None:
    config = _config(tmp_path)
    malformed_dir = tmp_path / "runs" / "malformed"
    malformed_dir.mkdir(parents=True)
    (malformed_dir / "record.json").write_text("not-json", encoding="utf-8")
    wrong_shape_dir = tmp_path / "runs" / "wrong-shape"
    wrong_shape_dir.mkdir()
    (wrong_shape_dir / "record.json").write_text("[]", encoding="utf-8")

    result = cli.main(["--config", str(config), "summarize"])
    captured = capsys.readouterr()

    assert result == 1
    assert json.loads(captured.out) == []
    assert "Warning: skipping" in captured.err
    assert "expected a JSON object" in captured.err
