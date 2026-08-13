from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from .models import TokenUsage

TOKEN_FIELDS = (
    "input_tokens",
    "cached_input_tokens",
    "cache_write_input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
)


def _parse_usage(
    value: object, line_number: int, warnings: list[str]
) -> TokenUsage | None:
    if not isinstance(value, dict):
        warnings.append(f"Invalid usage at line {line_number}")
        return None

    normalized: dict[str, int] = {}
    valid = True
    for field_name in TOKEN_FIELDS:
        field_value = value.get(field_name, 0)
        if type(field_value) is not int or field_value < 0:
            warnings.append(
                f"Invalid {field_name} at line {line_number}: "
                "expected a non-negative integer"
            )
            normalized[field_name] = 0
            valid = False
        else:
            normalized[field_name] = field_value

    if (
        normalized["cached_input_tokens"] + normalized["cache_write_input_tokens"]
        > normalized["input_tokens"]
    ):
        warnings.append(f"Input token breakdown exceeds total at line {line_number}")
        valid = False
    if normalized["reasoning_output_tokens"] > normalized["output_tokens"]:
        warnings.append(f"Reasoning tokens exceed output tokens at line {line_number}")
        valid = False

    return TokenUsage.from_mapping(normalized) if valid else None


@dataclass
class ParsedEvents:
    root_thread_id: str | None = None
    child_thread_ids: set[str] = field(default_factory=set)
    thread_usages: dict[str, TokenUsage] = field(default_factory=dict)
    usage: TokenUsage = field(default_factory=TokenUsage)
    command_count: int = 0
    file_change_count: int = 0
    warnings: list[str] = field(default_factory=list)
    error_messages: list[str] = field(default_factory=list)
    turn_failed: bool = False
    completed_turn_count: int = 0
    usage_valid: bool = True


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
            thread_key = str(thread_id)
            usage = _parse_usage(event.get("usage"), line_number, parsed.warnings)
            if usage is None:
                parsed.thread_usages.pop(thread_key, None)
                parsed.usage_valid = False
            else:
                parsed.thread_usages[thread_key] = usage
            parsed.completed_turn_count += 1
        elif event_type in {"error", "turn.failed"}:
            if event_type == "turn.failed":
                parsed.turn_failed = True
            message = event.get("message")
            if not isinstance(message, str):
                error = event.get("error")
                if isinstance(error, str):
                    message = error
                elif isinstance(error, dict):
                    message = error.get("message")
            if isinstance(message, str) and message.strip():
                parsed.error_messages.append(message.strip())
                parsed.warnings.append(f"Codex {event_type}: {message.strip()}")
            else:
                parsed.warnings.append(f"Codex {event_type} without a message")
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
                if isinstance(receiver_ids, list):
                    valid_ids = {
                        thread_id
                        for thread_id in receiver_ids
                        if isinstance(thread_id, str) and thread_id.strip()
                    }
                    parsed.child_thread_ids.update(valid_ids)
                    valid_receiver_ids = all(
                        isinstance(thread_id, str) and bool(thread_id.strip())
                        for thread_id in receiver_ids
                    )
                else:
                    valid_receiver_ids = False
                if not valid_receiver_ids:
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


def _receiver_thread_ids(value: object) -> set[str]:
    if isinstance(value, dict):
        receiver_ids = value.get("receiver_thread_ids")
        found = (
            {
                thread_id
                for thread_id in receiver_ids
                if isinstance(thread_id, str) and thread_id.strip()
            }
            if isinstance(receiver_ids, list)
            else set()
        )
        for nested in value.values():
            found.update(_receiver_thread_ids(nested))
        return found
    if isinstance(value, list):
        found: set[str] = set()
        for nested in value:
            found.update(_receiver_thread_ids(nested))
        return found
    return set()


def parse_rollout(
    lines: Iterable[str],
) -> tuple[TokenUsage | None, set[str], list[str]]:
    """Return final cumulative usage and spawned children from a rollout."""
    usage = None
    child_thread_ids: set[str] = set()
    warnings: list[str] = []
    for line_number, raw in enumerate(lines, start=1):
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            warnings.append(f"Malformed rollout JSONL at line {line_number}")
            usage = None
            continue
        child_thread_ids.update(_receiver_thread_ids(event))
        if not isinstance(event, dict) or event.get("type") != "event_msg":
            continue
        payload = event.get("payload")
        if not isinstance(payload, dict) or payload.get("type") != "token_count":
            continue
        info = payload.get("info")
        if not isinstance(info, dict):
            continue
        total = info.get("total_token_usage")
        if not isinstance(total, dict):
            continue
        usage = _parse_usage(total, line_number, warnings)
    return usage, child_thread_ids, warnings


def parse_rollout_usage(lines: Iterable[str]) -> TokenUsage | None:
    """Return the last cumulative usage total from a Codex rollout."""
    usage, _, _ = parse_rollout(lines)
    return usage


def load_thread_usages(
    codex_home: Path,
    thread_ids: Iterable[str],
    *,
    usage_optional_ids: Iterable[str] = (),
) -> tuple[dict[str, TokenUsage], set[str], list[str]]:
    """Load final usage recursively for child and descendant threads."""
    usages: dict[str, TokenUsage] = {}
    supplied_thread_ids = set(thread_ids)
    discovered = {
        thread_id
        for thread_id in supplied_thread_ids
        if isinstance(thread_id, str) and thread_id.strip()
    }
    usage_optional = set(usage_optional_ids)
    warnings = [
        "Invalid child thread ID"
        for thread_id in supplied_thread_ids
        if not isinstance(thread_id, str) or not thread_id.strip()
    ]
    if not discovered:
        return usages, discovered, warnings
    search_roots = (codex_home / "sessions", codex_home / "archived_sessions")
    rollout_paths: list[Path] = []
    for root in search_roots:
        if not root.exists():
            continue
        try:
            rollout_paths.extend(root.rglob("rollout-*.jsonl"))
        except OSError as error:
            warnings.append(f"Could not search {root} for child telemetry: {error}")

    pending = sorted(discovered)
    processed: set[str] = set()
    while pending:
        thread_id = pending.pop(0)
        if thread_id in processed:
            continue
        processed.add(thread_id)
        candidates = [path for path in rollout_paths if path.stem.endswith(thread_id)]
        if not candidates:
            if thread_id not in usage_optional:
                warnings.append(f"Missing usage telemetry for child thread {thread_id}")
            continue
        descendants: set[str] = set()
        try:
            path = max(candidates, key=lambda candidate: candidate.stat().st_mtime_ns)
            with path.open(encoding="utf-8") as handle:
                usage, descendants, rollout_warnings = parse_rollout(handle)
        except (OSError, UnicodeError) as error:
            warnings.append(
                f"Could not read usage for child thread {thread_id}: {error}"
            )
            continue
        warnings.extend(
            f"Child thread {thread_id}: {warning}" for warning in rollout_warnings
        )
        if usage is None:
            if thread_id not in usage_optional:
                warnings.append(f"Missing usage telemetry for child thread {thread_id}")
        else:
            usages[thread_id] = usage
        new_descendants = descendants - discovered
        discovered.update(new_descendants)
        pending.extend(sorted(new_descendants))
    return usages, discovered, warnings
