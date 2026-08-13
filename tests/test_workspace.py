from pathlib import Path

from benchmark.models import RunSpec
from benchmark.workspace import prepare_workspace


def _spec(tmp_path: Path) -> RunSpec:
    starter = tmp_path / "starter"
    overlay = tmp_path / "overlay"
    starter.mkdir()
    overlay.mkdir()
    prompt = tmp_path / "prompt.md"
    prompt.write_text("task", encoding="utf-8")
    return RunSpec(
        task_id="task",
        variant="vanilla",
        model="model",
        reasoning_effort="medium",
        timeout_minutes=1,
        task_prompt=prompt,
        starter_snapshot=starter,
        overlay=overlay,
        results_dir=tmp_path / "runs",
    )


def test_prepare_workspace_excludes_local_machine_artifacts(tmp_path: Path) -> None:
    spec = _spec(tmp_path)
    (spec.starter_snapshot / "app.py").write_text("print('app')", encoding="utf-8")
    (spec.starter_snapshot / "__pycache__").mkdir()
    (spec.starter_snapshot / "__pycache__" / "app.pyc").write_bytes(b"bytecode")
    (spec.starter_snapshot / ".env").write_text("SECRET=value", encoding="utf-8")
    (spec.overlay / ".agents" / "skills").mkdir(parents=True)
    (spec.overlay / ".agents" / "skills" / "SKILL.md").write_text(
        "instructions", encoding="utf-8"
    )

    workspace = prepare_workspace(spec, tmp_path / "workspace")

    assert (workspace / "app.py").is_file()
    assert (workspace / ".agents" / "skills" / "SKILL.md").is_file()
    assert not (workspace / "__pycache__").exists()
    assert not (workspace / ".env").exists()
