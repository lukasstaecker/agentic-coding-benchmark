from __future__ import annotations

import argparse
import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

SECRET_RE = re.compile(r"(?i)(api[_-]?key|token|password|secret)\s*[:=]\s*\S+")
PATH_RE = re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\)[^\s\"']+")


def redact_label(value: str) -> str:
    value = SECRET_RE.sub(r"\1=[REDACTED]", value)
    value = PATH_RE.sub("[LOCAL_PATH]", value)
    return value[:160]


def _lane(item: dict[str, Any], thread_lanes: dict[str, str]) -> str:
    thread_id = str(item.get("thread_id") or "")
    return thread_lanes.get(thread_id, "main")


def sanitize_events(lines: Iterable[str], run_id: str) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    thread_lanes: dict[str, str] = {}
    adviser_lanes = iter(("geometry", "ux", "qa"))
    for raw in lines:
        try:
            event = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        event_type = str(event.get("type", ""))
        item = event.get("item") or {}
        item_type = str(item.get("type", ""))
        if item_type == "collab_tool_call":
            for receiver in item.get("receiver_thread_ids") or []:
                if receiver not in thread_lanes:
                    thread_lanes[str(receiver)] = next(adviser_lanes, "main")
        label = ""
        kind = item_type or event_type
        if event_type == "thread.started":
            label = "Started coding run"
        elif item_type == "command_execution":
            label = "Ran a workspace command"
        elif item_type == "file_change":
            count = len(item.get("changes") or [])
            label = f"Updated {count} workspace file{'s' if count != 1 else ''}"
        elif item_type == "collab_tool_call":
            label = "Consulted read-only adviser"
        elif event_type == "turn.completed":
            label = "Completed coding turn"
        if label:
            events.append(
                {
                    "sequence": len(events) + 1,
                    "lane": _lane({**item, "thread_id": item.get("thread_id") or event.get("thread_id")}, thread_lanes),
                    "kind": kind,
                    "label": redact_label(label),
                    "status": "completed" if "completed" in event_type else "started",
                }
            )
    return {"schema_version": 1, "run_id": run_id, "events": events}


def sanitize_file(source: Path, destination: Path, run_id: str) -> None:
    value = sanitize_events(source.read_text(encoding="utf-8").splitlines(), run_id)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a sanitized ordered event sidecar")
    parser.add_argument("--source", type=Path, required=True, help="Raw Codex JSONL event file")
    parser.add_argument("--output", type=Path, required=True, help="Sanitized timeline JSON")
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args(argv)
    sanitize_file(args.source, args.output, args.run_id)
    print(f"Wrote sanitized timeline to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
