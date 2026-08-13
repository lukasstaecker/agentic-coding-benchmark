import json

from dashboard.timeline import main, redact_label, sanitize_events


def test_redaction_removes_paths_and_secrets():
    value = redact_label("api_key=supersecret /Users/alice/project/file.py")
    assert "supersecret" not in value
    assert "/Users/alice" not in value
    assert "[REDACTED]" in value
    assert "[LOCAL_PATH]" in value


def test_sanitizer_preserves_order_assigns_lanes_and_drops_output():
    lines = [
        json.dumps({"type": "thread.started", "thread_id": "root"}),
        json.dumps({"type": "item.completed", "item": {"type": "collab_tool_call", "receiver_thread_ids": ["child"]}}),
        json.dumps({"type": "item.completed", "thread_id": "child", "item": {"type": "command_execution", "output": "secret output"}}),
        "not json",
    ]
    result = sanitize_events(lines, "run")
    assert [item["sequence"] for item in result["events"]] == [1, 2, 3]
    assert result["events"][-1]["lane"] == "geometry"
    assert "secret output" not in json.dumps(result)


def test_timeline_cli_writes_sanitized_sidecar(tmp_path):
    source = tmp_path / "events.jsonl"
    output = tmp_path / "nested/timeline.json"
    source.write_text(json.dumps({"type": "thread.started", "thread_id": "root"}), encoding="utf-8")
    assert main(["--source", str(source), "--output", str(output), "--run-id", "r"]) == 0
    assert json.loads(output.read_text(encoding="utf-8"))["run_id"] == "r"
