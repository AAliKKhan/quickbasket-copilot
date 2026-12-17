"""Private logging: one JSON line per event, with personal data hidden."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from copilot.safety import mask_pii

MESSAGE_TEXT_LIMIT = 500
BLOCKED_TEXT_LIMIT = 200
BLOCKED_EVENTS = ("guardrail_blocked", "prompt_leak_blocked")
SECRET_LABEL = "[KEY]"
SECRET_SUFFIXES = ("_API_KEY",)
SUMMARY_KEYS = (
    "messages_in",
    "messages_out",
    "tool_calls",
    "tool_errors",
    "blocked",
    "refunds_approved",
    "refunds_rejected",
    "errors",
)


def _secret_values() -> list[str]:
    """Return the non-empty API-key values currently in the environment."""
    values = [
        value
        for name, value in os.environ.items()
        if name.endswith(SECRET_SUFFIXES) and len(value.strip()) >= 8
    ]
    return sorted({value.strip() for value in values}, key=len, reverse=True)


def _hide_secrets(text: str) -> str:
    hidden = text
    for secret in _secret_values():
        hidden = hidden.replace(secret, SECRET_LABEL)
    return hidden


def _text_limit(event: str) -> int:
    return BLOCKED_TEXT_LIMIT if event in BLOCKED_EVENTS else MESSAGE_TEXT_LIMIT


def _clean(value: Any, *, event: str, key: str) -> Any:
    """Mask personal data and secrets and cut logged text; recurse into containers."""
    limit = _text_limit(event)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        cleaned = _hide_secrets(mask_pii(value))
        if key == "text":
            cleaned = cleaned[:limit]
        return cleaned
    if isinstance(value, dict):
        return {
            str(item_key): _clean(item_value, event=event, key=str(item_key))
            for item_key, item_value in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_clean(item, event=event, key=key) for item in value]
    return _hide_secrets(mask_pii(str(value)))


def log_event(
    path: str | Path, event: str, level: str = "INFO", **fields: Any
) -> dict[str, Any]:
    """Append one event to the JSON Lines log and return the record written."""
    log_path = Path(path)
    record: dict[str, Any] = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "level": level,
        "event": event,
    }
    thread_id = fields.pop("thread_id", None)
    if thread_id is not None:
        record["thread_id"] = thread_id
    for key, value in fields.items():
        record[key] = _clean(value, event=event, key=key)

    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def _read_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                records.append(record)
    return records


def _is_approved_refund(record: dict[str, Any]) -> bool:
    return (
        record.get("event") == "approval"
        and record.get("tool") == "issue_refund"
        and record.get("decision") in ("approve", "auto")
    )


def _is_rejected_refund(record: dict[str, Any]) -> bool:
    return (
        record.get("event") == "approval"
        and record.get("tool") == "issue_refund"
        and record.get("decision") == "reject"
    )


def _is_tool_error(record: dict[str, Any]) -> bool:
    return record.get("event") == "tool_call" and record.get("ok") is False


def read_events(path: str | Path, limit: int | None = None) -> list[dict[str, Any]]:
    """Read the parseable records of a log file, or only the last `limit` of them."""
    records = _read_records(Path(path))
    if limit is None:
        return records
    if limit <= 0:
        return []
    return records[-limit:]


def summarize_logs(path: str | Path) -> dict[str, int]:
    """Count the main events of a log file; a missing file gives all zeros."""
    summary = {key: 0 for key in SUMMARY_KEYS}
    for record in read_events(path):
        event = record.get("event")
        if event == "message_in":
            summary["messages_in"] += 1
        elif event == "message_out":
            summary["messages_out"] += 1
        elif event == "tool_call":
            summary["tool_calls"] += 1
        elif event in BLOCKED_EVENTS:
            summary["blocked"] += 1
        if _is_tool_error(record):
            summary["tool_errors"] += 1
        if _is_approved_refund(record):
            summary["refunds_approved"] += 1
        if _is_rejected_refund(record):
            summary["refunds_rejected"] += 1
        if record.get("level") == "ERROR":
            summary["errors"] += 1
    return summary
