from benchmark.events import aggregate_thread_usage, parse_jsonl
from benchmark.models import TokenUsage


def test_parse_jsonl_collects_usage_and_unique_children() -> None:
    events = [
        '{"type":"thread.started","thread_id":"root"}',
        '{"type":"item.completed","item":{"type":"collab_tool_call","receiver_thread_ids":["child","child"]}}',
        '{"type":"item.completed","item":{"type":"command_execution"}}',
        '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":2,"reasoning_output_tokens":1}}',
        "not-json",
    ]
    parsed = parse_jsonl(events)
    assert parsed.root_thread_id == "root"
    assert parsed.child_thread_ids == {"child"}
    assert parsed.command_count == 1
    assert parsed.usage.output_tokens == 2
    assert parsed.warnings == ["Malformed JSONL at line 5"]


def test_aggregate_uses_one_total_per_thread() -> None:
    total = aggregate_thread_usage(
        {"root": TokenUsage(input_tokens=10), "child": TokenUsage(input_tokens=5)}
    )
    assert total.input_tokens == 15
