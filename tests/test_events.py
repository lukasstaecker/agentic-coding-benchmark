from benchmark.events import (
    aggregate_thread_usage,
    load_thread_usages,
    parse_jsonl,
    parse_rollout_usage,
)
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

    assert parsed.usage == TokenUsage()
    assert not parsed.usage_valid
    assert parsed.warnings == [
        "Invalid cached_input_tokens at line 2: expected a non-negative integer",
        "Invalid output_tokens at line 2: expected a non-negative integer",
    ]


def test_parse_jsonl_rejects_empty_child_thread_id() -> None:
    parsed = parse_jsonl(
        [
            '{"type":"thread.started","thread_id":"root"}',
            '{"type":"item.completed","item":{"type":"collab_tool_call","receiver_thread_ids":[""]}}',
            '{"type":"turn.completed","usage":{"input_tokens":1}}',
        ]
    )

    assert parsed.child_thread_ids == set()
    assert parsed.warnings == ["Invalid receiver thread IDs at line 2"]


def test_parse_jsonl_warns_for_missing_terminal_events() -> None:
    parsed = parse_jsonl(
        ['{"type":"item.completed","item":{"type":"command_execution"}}']
    )

    assert parsed.warnings == [
        "Missing root thread ID",
        "Missing turn.completed event",
    ]


def test_parse_jsonl_collects_error_event_messages() -> None:
    parsed = parse_jsonl(
        [
            '{"type":"thread.started","thread_id":"root"}',
            '{"type":"error","message":"Temporary failure in name resolution"}',
            '{"type":"turn.failed","error":{"message":"Status 429"}}',
            '{"type":"error","error":"Model not found"}',
        ]
    )

    assert parsed.error_messages == [
        "Temporary failure in name resolution",
        "Status 429",
        "Model not found",
    ]
    assert parsed.turn_failed
    assert parsed.warnings == [
        "Codex error: Temporary failure in name resolution",
        "Codex turn.failed: Status 429",
        "Codex error: Model not found",
        "Missing turn.completed event",
    ]


def test_invalid_final_rollout_usage_does_not_reuse_older_total() -> None:
    usage = parse_rollout_usage(
        [
            '{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"input_tokens":7}}}}',
            '{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"input_tokens":-1}}}}',
        ]
    )

    assert usage is None


def test_malformed_final_rollout_line_invalidates_older_total() -> None:
    usage = parse_rollout_usage(
        [
            '{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"input_tokens":7}}}}',
            "not-json",
        ]
    )

    assert usage is None


def test_turn_usage_discovers_child_thread() -> None:
    parsed = parse_jsonl(
        [
            '{"type":"thread.started","thread_id":"root"}',
            '{"type":"turn.completed","thread_id":"child","usage":{"input_tokens":5}}',
        ]
    )

    assert parsed.child_thread_ids == {"child"}
    assert parsed.usage.input_tokens == 5


def test_parse_rollout_usage_uses_last_cumulative_total() -> None:
    lines = [
        '{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"input_tokens":5,"output_tokens":1}}}}',
        "not-json",
        '{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"input_tokens":8,"output_tokens":2}}}}',
    ]

    usage = parse_rollout_usage(lines)

    assert usage == TokenUsage(input_tokens=8, output_tokens=2)


def test_load_thread_usages_reads_child_rollout(tmp_path) -> None:
    rollout_dir = tmp_path / "sessions" / "2026" / "08" / "13"
    rollout_dir.mkdir(parents=True)
    (rollout_dir / "rollout-2026-08-13-child.jsonl").write_text(
        '{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"input_tokens":7,"output_tokens":3}}}}\n',
        encoding="utf-8",
    )

    usages, discovered, warnings = load_thread_usages(tmp_path, ["child", "missing"])

    assert usages == {"child": TokenUsage(input_tokens=7, output_tokens=3)}
    assert discovered == {"child", "missing"}
    assert warnings == ["Missing usage telemetry for child thread missing"]


def test_load_thread_usages_recurses_into_descendants(tmp_path) -> None:
    rollout_dir = tmp_path / "sessions" / "2026" / "08" / "13"
    rollout_dir.mkdir(parents=True)
    (rollout_dir / "rollout-parent.jsonl").write_text(
        '{"receiver_thread_ids":["grandchild"]}\n'
        '{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"input_tokens":7}}}}',
        encoding="utf-8",
    )
    (rollout_dir / "rollout-grandchild.jsonl").write_text(
        '{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"input_tokens":3}}}}',
        encoding="utf-8",
    )

    usages, discovered, warnings = load_thread_usages(tmp_path, ["parent"])

    assert usages == {
        "parent": TokenUsage(input_tokens=7),
        "grandchild": TokenUsage(input_tokens=3),
    }
    assert discovered == {"parent", "grandchild"}
    assert warnings == []


def test_load_thread_usages_skips_search_when_no_children(tmp_path) -> None:
    inaccessible = tmp_path / "sessions"
    inaccessible.write_text("not a directory", encoding="utf-8")

    usages, discovered, warnings = load_thread_usages(tmp_path, [])

    assert usages == {}
    assert discovered == set()
    assert warnings == []


def test_load_thread_usages_rejects_empty_thread_id(tmp_path) -> None:
    rollout_dir = tmp_path / "sessions"
    rollout_dir.mkdir()
    (rollout_dir / "rollout-unrelated.jsonl").write_text(
        '{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"input_tokens":99}}}}',
        encoding="utf-8",
    )

    usages, discovered, warnings = load_thread_usages(tmp_path, [""])

    assert usages == {}
    assert discovered == set()
    assert warnings == ["Invalid child thread ID"]


def test_load_thread_usages_warns_for_invalid_token_values(tmp_path) -> None:
    rollout_dir = tmp_path / "sessions"
    rollout_dir.mkdir()
    (rollout_dir / "rollout-child.jsonl").write_text(
        '{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"input_tokens":-1,"output_tokens":true}}}}',
        encoding="utf-8",
    )

    usages, _, warnings = load_thread_usages(tmp_path, ["child"])

    assert usages == {}
    assert warnings == [
        "Child thread child: Invalid input_tokens at line 1: expected a non-negative integer",
        "Child thread child: Invalid output_tokens at line 1: expected a non-negative integer",
        "Missing usage telemetry for child thread child",
    ]


def test_load_thread_usages_allows_inline_usage_without_rollout(tmp_path) -> None:
    usages, discovered, warnings = load_thread_usages(
        tmp_path, ["child"], usage_optional_ids=["child"]
    )

    assert usages == {}
    assert discovered == {"child"}
    assert warnings == []
