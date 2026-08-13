from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field

from .models import TokenUsage


@dataclass
class ParsedEvents:
    root_thread_id: str | None = None
    child_thread_ids: set[str] = field(default_factory=set)
    usage: TokenUsage = field(default_factory=TokenUsage)
    command_count: int = 0
    file_change_count: int = 0
    warnings: list[str] = field(default_factory=list)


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

        event_type = event.get("type")
        if event_type == "thread.started":
            parsed.root_thread_id = event.get("thread_id")
        elif event_type == "turn.completed":
            parsed.usage = TokenUsage.from_mapping(event.get("usage"))
        elif event_type in {"item.started", "item.completed"}:
            item = event.get("item") or {}
            item_type = item.get("type")
            if event_type == "item.completed" and item_type == "command_execution":
                parsed.command_count += 1
            if event_type == "item.completed" and item_type == "file_change":
                parsed.file_change_count += len(item.get("changes") or [])
            if item_type == "collab_tool_call":
                parsed.child_thread_ids.update(item.get("receiver_thread_ids") or [])
    if parsed.root_thread_id:
        parsed.child_thread_ids.discard(parsed.root_thread_id)
    return parsed


def aggregate_thread_usage(usages: dict[str, TokenUsage]) -> TokenUsage:
    """Sum exactly one final total for every unique thread id."""
    total = TokenUsage()
    for usage in usages.values():
        total = total + usage
    return total
