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


def test_parse_jsonl_aggregates_final_usage_for_each_thread() -> None:
    events = [
        '{"type":"thread.started","thread_id":"root"}',
        '{"type":"thread.started","thread_id":"child"}',
        '{"type":"turn.completed","thread_id":"root","usage":{"input_tokens":10}}',
        '{"type":"turn.completed","thread_id":"child","usage":{"input_tokens":5}}',
        '{"type":"turn.completed","thread_id":"child","usage":{"input_tokens":7}}',
    ]

    parsed = parse_jsonl(events)

    assert parsed.root_thread_id == "root"
    assert parsed.child_thread_ids == {"child"}
    assert parsed.usage.input_tokens == 17


def test_parse_jsonl_preserves_usage_without_thread_ids() -> None:
    events = [
        '{"type":"turn.completed","usage":{"input_tokens":10}}',
        '{"type":"turn.completed","usage":{"input_tokens":12}}',
    ]

    parsed = parse_jsonl(events)

    assert parsed.usage.input_tokens == 12


def test_parse_jsonl_warns_for_invalid_event_shapes() -> None:
    events = [
        "[]",
        '{"type":"turn.completed","usage":"invalid"}',
        '{"type":"turn.completed","usage":{"input_tokens":"invalid"}}',
        '{"type":"item.completed","item":"invalid"}',
        '{"type":"item.completed","item":{"type":"file_change","changes":"invalid"}}',
        '{"type":"item.completed","item":{"type":"collab_tool_call","receiver_thread_ids":"child"}}',
    ]

    parsed = parse_jsonl(events)

    assert parsed.usage == TokenUsage()
    assert parsed.warnings == [
        "Invalid event at line 1",
        "Invalid usage at line 2",
        "Invalid input_tokens at line 3: expected a non-negative integer",
        "Invalid item at line 4",
        "Invalid file changes at line 5",
        "Invalid receiver thread IDs at line 6",
        "Missing root thread ID",
    ]


def test_parse_jsonl_warns_for_inconsistent_token_totals() -> None:
    events = [
        '{"type":"thread.started","thread_id":"root"}',
        '{"type":"turn.completed","usage":{"input_tokens":10,"cached_input_tokens":8,"cache_write_input_tokens":4,"output_tokens":2,"reasoning_output_tokens":3}}',
    ]

    parsed = parse_jsonl(events)

    assert parsed.warnings == [
        "Input token breakdown exceeds total at line 2",
        "Reasoning tokens exceed output tokens at line 2",
    ]


def test_parse_jsonl_rejects_negative_and_boolean_token_values() -> None:
    parsed = parse_jsonl(
        [
            '{"type":"thread.started","thread_id":"root"}',
            '{"type":"turn.completed","usage":{"input_tokens":10,"cached_input_tokens":true,"output_tokens":-2}}',
        ]
    )

    assert parsed.usage.input_tokens == 10
    assert parsed.usage.cached_input_tokens == 0
    assert parsed.usage.output_tokens == 0
    assert parsed.warnings == [
        "Invalid cached_input_tokens at line 2: expected a non-negative integer",
        "Invalid output_tokens at line 2: expected a non-negative integer",
    ]


def test_parse_jsonl_warns_for_missing_terminal_events() -> None:
    parsed = parse_jsonl(
        ['{"type":"item.completed","item":{"type":"command_execution"}}']
    )

    assert parsed.warnings == [
        "Missing root thread ID",
        "Missing turn.completed event",
    ]


def test_turn_usage_discovers_child_thread() -> None:
    parsed = parse_jsonl(
        [
            '{"type":"thread.started","thread_id":"root"}',
            '{"type":"turn.completed","thread_id":"child","usage":{"input_tokens":5}}',
        ]
    )

    assert parsed.child_thread_ids == {"child"}
    assert parsed.usage.input_tokens == 5
