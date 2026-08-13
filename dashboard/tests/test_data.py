import json
from pathlib import Path

from dashboard.data import load_dashboard_data, pareto_run_ids, quality_score


def write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def record(run_id: str, marker: str = "sample") -> dict:
    return {"run_id": run_id, "anonymous_label": "A", "variant": marker, "exit_status": "success",
            "evaluation": {"automated_score": 30, "human_score": 7}}


def test_loads_exactly_three_packaged_samples():
    data = load_dashboard_data()
    assert data.using_samples
    assert len(data.records) == 3
    assert all(item["is_demo_data"] for item in data.records)


def test_real_records_replace_samples_and_sanitized_wins(tmp_path):
    write(tmp_path / "dashboard/sample_data/runs/sample.json", record("same", "sample"))
    write(tmp_path / "runs/one/record.json", record("same", "local"))
    write(tmp_path / "results/official.json", record("same", "sanitized"))
    write(tmp_path / "results/broken.json", "not a record")
    data = load_dashboard_data(tmp_path)
    assert not data.using_samples
    assert len(data.records) == 1
    assert data.records[0]["variant"] == "sanitized"


def test_malformed_json_is_skipped(tmp_path):
    path = tmp_path / "dashboard/sample_data/runs/bad.json"
    path.parent.mkdir(parents=True)
    path.write_text("{", encoding="utf-8")
    data = load_dashboard_data(tmp_path)
    assert not data.records
    assert data.warnings


def test_judge_score_overrides_legacy_human_score():
    class Score:
        total = 22
    assert quality_score(record("r"), Score()) == 52
    assert quality_score(record("r")) == 37


def test_pareto_handles_dominance_ties_failures_and_zero_cost():
    rows = [
        {"run_id": "free", "cost": 0, "quality": 50, "exit_status": "completed"},
        {"run_id": "better", "cost": 1, "quality": 80, "exit_status": "success"},
        {"run_id": "tie", "cost": 1, "quality": 80, "exit_status": "success"},
        {"run_id": "dominated", "cost": 2, "quality": 70, "exit_status": "success"},
        {"run_id": "failed", "cost": 0, "quality": 100, "exit_status": "failed"},
    ]
    assert pareto_run_ids(rows) == {"free", "better", "tie"}
