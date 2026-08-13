import pytest

from dashboard.contracts import JudgeRecord, TimelineRecord


def test_timeline_rejects_unknown_lane_and_out_of_order_events():
    with pytest.raises(ValueError, match="Unknown"):
        TimelineRecord.from_dict({"schema_version": 1, "run_id": "r", "events": [{"sequence": 1, "lane": "writer", "kind": "x", "label": "x"}]})
    with pytest.raises(ValueError, match="ordered"):
        TimelineRecord.from_dict({"schema_version": 1, "run_id": "r", "events": [
            {"sequence": 2, "lane": "main", "kind": "x", "label": "x"},
            {"sequence": 1, "lane": "main", "kind": "x", "label": "x"}]})


def test_judge_record_validates_score_bounds_and_total():
    value = {"schema_version": 1, "rubric_version": "v1", "prompt_version": "p", "model": "m",
             "reasoning_effort": "medium", "attempt_count": 1, "usage": {}, "estimated_usd": 0,
             "scores": [{"run_id": "r", "anonymous_label": "A", "visual_polish": 15,
                         "workflow_clarity": 10, "reconstruction_plausibility": 10,
                         "honest_limitations": 5, "total": 39, "rationale": [], "evidence_gaps": []}]}
    with pytest.raises(ValueError, match="total"):
        JudgeRecord.from_dict(value)
