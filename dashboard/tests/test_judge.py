import io
import json
import urllib.error

import pytest

from dashboard.judge import calculate_judge_cost, load_evidence, run_judge


def valid_score(run_id="r", label="A"):
    return {"run_id": run_id, "anonymous_label": label, "visual_polish": 10,
            "workflow_clarity": 8, "reconstruction_plausibility": 7,
            "honest_limitations": 4, "total": 29, "rationale": ["Visible evidence"], "evidence_gaps": []}


def response(scores=None):
    return {"id": "resp", "output_text": json.dumps({"scores": scores or [valid_score()]}),
            "usage": {"input_tokens": 1000, "output_tokens": 100,
                      "input_tokens_details": {"cached_tokens": 200}}}


def evidence():
    return [{"run_id": "r", "anonymous_label": "A", "automated_evaluation": {}, "screenshots": []}]


def test_successful_judge_and_cost():
    result = run_judge(evidence(), "unused", sender=lambda payload, key: response())
    assert result["scores"][0]["total"] == 29
    assert result["estimated_usd"] == calculate_judge_cost(result["usage"])
    assert calculate_judge_cost({"input_tokens": 1000, "cached_input_tokens": 200, "output_tokens": 100}) == 0.0071


def test_malformed_output_and_missing_run_are_rejected():
    with pytest.raises(json.JSONDecodeError):
        run_judge(evidence(), "unused", sender=lambda payload, key: {"output_text": "{"})
    with pytest.raises(ValueError, match="every requested"):
        run_judge(evidence(), "unused", sender=lambda payload, key: response([valid_score("other")]))


def test_refusal_is_rejected():
    refused = {"output": [{"content": [{"type": "refusal", "refusal": "no"}]}]}
    with pytest.raises(ValueError, match="refused"):
        run_judge(evidence(), "unused", sender=lambda payload, key: refused)


def test_one_infrastructure_retry(monkeypatch):
    monkeypatch.setattr("dashboard.judge.time.sleep", lambda _: None)
    calls = 0
    def sender(payload, key):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise urllib.error.HTTPError("url", 429, "rate", {}, io.BytesIO())
        return response()
    result = run_judge(evidence(), "unused", sender=sender)
    assert calls == 2
    assert result["attempt_count"] == 2


def test_manifest_rejects_configuration_leak(tmp_path):
    evaluation = tmp_path / "eval.json"
    evaluation.write_text(json.dumps({"notes": ["The subagent variant looked good"]}), encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"apps": [{"run_id": "r", "anonymous_label": "A",
        "automated_evaluation": "eval.json", "screenshots": ["a.png", "b.png", "c.png"]}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="reveals"):
        load_evidence(manifest)
