import io
import json
import urllib.error

import pytest

from dashboard.judge import (
    _post_responses,
    build_request,
    calculate_judge_cost,
    load_evidence,
    main,
    run_judge,
)


def valid_score(label="A"):
    return {"anonymous_label": label, "visual_polish": 10,
            "workflow_clarity": 8, "reconstruction_plausibility": 7,
            "honest_limitations": 4, "total": 29, "rationale": ["Visible evidence"], "evidence_gaps": []}


def response(scores=None):
    return {"id": "resp", "output_text": json.dumps({"scores": scores or [valid_score()]}),
            "usage": {"input_tokens": 1000, "output_tokens": 100,
                      "input_tokens_details": {"cached_tokens": 200}}}


def evidence():
    return [{"run_id": "20260813-skills-secret", "anonymous_label": "A",
             "automated_evaluation": {}, "screenshots": [], "evidence_gaps": []}]


def test_successful_judge_and_cost():
    result = run_judge(
        evidence(), "https://example.openai.azure.com", "unused",
        sender=lambda payload, endpoint, key: response(),
    )
    assert result["scores"][0]["run_id"] == "20260813-skills-secret"
    assert result["scores"][0]["total"] == 29
    assert result["estimated_usd"] == calculate_judge_cost(result["usage"])
    assert calculate_judge_cost({"input_tokens": 1000, "cached_input_tokens": 200, "output_tokens": 100}) == 0.0071


def test_malformed_output_and_missing_run_are_rejected():
    with pytest.raises(json.JSONDecodeError):
        run_judge(
            evidence(), "https://example.openai.azure.com", "unused",
            sender=lambda payload, endpoint, key: {"output_text": "{"},
        )
    with pytest.raises(ValueError, match="every anonymous app"):
        run_judge(
            evidence(), "https://example.openai.azure.com", "unused",
            sender=lambda payload, endpoint, key: response([valid_score(label="B")]),
        )


def test_request_uses_only_blind_label_not_canonical_run_id():
    request = build_request(evidence())
    rendered = json.dumps(request)
    assert "20260813-skills-secret" not in rendered
    texts = [item["text"] for item in request["input"][0]["content"] if item["type"] == "input_text"]
    assert any('"anonymous_label": "A"' in text for text in texts)


def test_refusal_is_rejected():
    refused = {"output": [{"content": [{"type": "refusal", "refusal": "no"}]}]}
    with pytest.raises(ValueError, match="refused"):
        run_judge(
            evidence(), "https://example.openai.azure.com", "unused",
            sender=lambda payload, endpoint, key: refused,
        )


def test_one_infrastructure_retry(monkeypatch):
    monkeypatch.setattr("dashboard.judge.time.sleep", lambda _: None)
    calls = 0
    def sender(payload, endpoint, key):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise urllib.error.HTTPError("url", 429, "rate", {}, io.BytesIO())
        return response()
    result = run_judge(evidence(), "https://example.openai.azure.com", "unused", sender=sender)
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


def test_missing_screenshot_roles_reach_prompt_and_result(tmp_path):
    evaluation = tmp_path / "eval.json"
    evaluation.write_text(json.dumps({"automated_score": 10}), encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"apps": [{"run_id": "official-skills-run",
        "anonymous_label": "A", "automated_evaluation": "eval.json",
        "screenshots": ["landing.png", "synthetic.png", "kallax.png"]}]}), encoding="utf-8")
    loaded, gaps = load_evidence(manifest)
    request_text = json.dumps(build_request(loaded))
    assert "official-skills-run" not in request_text
    assert "Missing expected screenshot: kallax_result" in request_text
    assert len(gaps) == 3
    result = run_judge(
        loaded, "https://example.openai.azure.com", "unused",
        sender=lambda payload, endpoint, key: response(),
    )
    assert "Missing expected screenshot: kallax_result" in result["scores"][0]["evidence_gaps"]


def test_azure_sender_uses_foundry_endpoint_and_api_key(monkeypatch):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return b'{"id": "resp"}'

    def urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("dashboard.judge.urllib.request.urlopen", urlopen)
    result = _post_responses(
        {"model": "judge-deployment"},
        "https://example.openai.azure.com/",
        "azure-secret",
    )

    request = captured["request"]
    assert request.full_url == "https://example.openai.azure.com/openai/v1/responses"
    assert request.get_header("Api-key") == "azure-secret"
    assert request.get_header("Authorization") is None
    assert captured["timeout"] == 120
    assert result == {"id": "resp"}


def test_live_cli_reads_azure_endpoint_and_key(monkeypatch, tmp_path):
    received = {}
    output = tmp_path / "judge.json"

    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://example.openai.azure.com")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "azure-secret")
    monkeypatch.setattr("dashboard.judge.load_evidence", lambda manifest: (evidence(), []))

    def fake_run_judge(loaded, endpoint, api_key):
        received.update(evidence=loaded, endpoint=endpoint, api_key=api_key)
        return {"sanitized": True}

    monkeypatch.setattr("dashboard.judge.run_judge", fake_run_judge)

    exit_code = main(["--manifest", str(tmp_path / "manifest.json"), "--output", str(output)])

    assert exit_code == 0
    assert received == {
        "evidence": evidence(),
        "endpoint": "https://example.openai.azure.com",
        "api_key": "azure-secret",
    }
    assert json.loads(output.read_text(encoding="utf-8")) == {"sanitized": True}


@pytest.mark.parametrize(
    ("endpoint", "expected"),
    [
        (
            "https://example.services.ai.azure.com/api/projects/demo",
            "https://example.services.ai.azure.com/api/projects/demo/openai/v1/responses",
        ),
        (
            "https://example.openai.azure.com/openai/v1/",
            "https://example.openai.azure.com/openai/v1/responses",
        ),
    ],
)
def test_azure_sender_accepts_resource_or_foundry_project_endpoint(monkeypatch, endpoint, expected):
    requested_urls = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return b"{}"

    def urlopen(request, timeout):
        requested_urls.append(request.full_url)
        return FakeResponse()

    monkeypatch.setattr("dashboard.judge.urllib.request.urlopen", urlopen)
    _post_responses({}, endpoint, "secret")
    assert requested_urls == [expected]
