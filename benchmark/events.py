from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field

from .models import TokenUsage

TOKEN_FIELDS = (
    "input_tokens",
    "cached_input_tokens",
    "cache_write_input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
)


def _parse_usage(value: object, line_number: int, warnings: list[str]) -> TokenUsage:
    if not isinstance(value, dict):
        warnings.append(f"Invalid usage at line {line_number}")
        return TokenUsage()

    normalized: dict[str, int] = {}
    for field_name in TOKEN_FIELDS:
        field_value = value.get(field_name, 0)
        if type(field_value) is not int or field_value < 0:
            warnings.append(
                f"Invalid {field_name} at line {line_number}: "
                "expected a non-negative integer"
            )
            normalized[field_name] = 0
        else:
            normalized[field_name] = field_value

    if (
        normalized["cached_input_tokens"] + normalized["cache_write_input_tokens"]
        > normalized["input_tokens"]
    ):
        warnings.append(f"Input token breakdown exceeds total at line {line_number}")
    if normalized["reasoning_output_tokens"] > normalized["output_tokens"]:
        warnings.append(f"Reasoning tokens exceed output tokens at line {line_number}")

    return TokenUsage.from_mapping(normalized)


@dataclass
class ParsedEvents:
    root_thread_id: str | None = None
    child_thread_ids: set[str] = field(default_factory=set)
    thread_usages: dict[str, TokenUsage] = field(default_factory=dict)
    usage: TokenUsage = field(default_factory=TokenUsage)
    command_count: int = 0
    file_change_count: int = 0
    warnings: list[str] = field(default_factory=list)
    completed_turn_count: int = 0


def parse_jsonl(lines: Iterable[str]) -> ParsedEvents:
    parsed = ParsedEvents()
    for line_number, raw in enumerate(lines, start=1):
        raw = raw.strip()
        if not raw:
            continue
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            parsed.warnings.append(f"Malformed JSONL at line {line_number}")
            continue
        if not isinstance(event, dict):
            parsed.warnings.append(f"Invalid event at line {line_number}")
            continue

        event_type = event.get("type")
        if not isinstance(event_type, str) or not event_type:
            parsed.warnings.append(f"Invalid event type at line {line_number}")
            continue
        if event_type == "thread.started":
            thread_id = event.get("thread_id")
            if not isinstance(thread_id, str) or not thread_id:
                parsed.warnings.append(f"Invalid thread ID at line {line_number}")
                continue
            if parsed.root_thread_id is None:
                parsed.root_thread_id = thread_id
            elif thread_id and thread_id != parsed.root_thread_id:
                parsed.child_thread_ids.add(thread_id)
        elif event_type == "turn.completed":
            thread_id = event.get("thread_id") or parsed.root_thread_id or "root"
            if not isinstance(thread_id, str):
                parsed.warnings.append(f"Invalid thread ID at line {line_number}")
                thread_id = parsed.root_thread_id or "root"
            elif thread_id != parsed.root_thread_id and parsed.root_thread_id:
                parsed.child_thread_ids.add(thread_id)
            parsed.thread_usages[str(thread_id)] = _parse_usage(
                event.get("usage"), line_number, parsed.warnings
            )
            parsed.completed_turn_count += 1
        elif event_type in {"item.started", "item.completed"}:
            item = event.get("item") or {}
            if not isinstance(item, dict):
                parsed.warnings.append(f"Invalid item at line {line_number}")
                continue
            item_type = item.get("type")
            if event_type == "item.completed" and item_type == "command_execution":
                parsed.command_count += 1
            if event_type == "item.completed" and item_type == "file_change":
                changes = item.get("changes") or []
                if isinstance(changes, list):
                    parsed.file_change_count += len(changes)
                else:
                    parsed.warnings.append(
                        f"Invalid file changes at line {line_number}"
                    )
            if item_type == "collab_tool_call":
                receiver_ids = item.get("receiver_thread_ids") or []
                if isinstance(receiver_ids, list) and all(
                    isinstance(thread_id, str) for thread_id in receiver_ids
                ):
                    parsed.child_thread_ids.update(receiver_ids)
                else:
                    parsed.warnings.append(
                        f"Invalid receiver thread IDs at line {line_number}"
                    )
    if parsed.root_thread_id:
        parsed.child_thread_ids.discard(parsed.root_thread_id)
    else:
        parsed.warnings.append("Missing root thread ID")
    if parsed.completed_turn_count == 0:
        parsed.warnings.append("Missing turn.completed event")
    parsed.usage = aggregate_thread_usage(parsed.thread_usages)
    return parsed


def aggregate_thread_usage(usages: dict[str, TokenUsage]) -> TokenUsage:
    """Sum exactly one final total for every unique thread id."""
    total = TokenUsage()
    for usage in usages.values():
        total = total + usage
    return total
