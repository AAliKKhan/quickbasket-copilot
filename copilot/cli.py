"""Terminal commands for QuickBasket support staff: chat and logs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command

from copilot.agent import _message_text, build_agent
from copilot.config import get_model
from copilot.logs import log_event, read_events, summarize_logs
from copilot.store import Store
from copilot.triage import triage_message

DEFAULT_LOG_PATH = "logs/copilot.jsonl"
APOLOGY = (
    "Sorry, something went wrong on my side. Please try again, "
    "or I can create a ticket for staff."
)
SUMMARY_LABELS: tuple[tuple[str, str], ...] = (
    ("messages_in", "Messages in"),
    ("messages_out", "Messages out"),
    ("tool_calls", "Tool calls"),
    ("tool_errors", "Tool errors"),
    ("blocked", "Blocked"),
    ("refunds_approved", "Refunds approved"),
    ("refunds_rejected", "Refunds rejected"),
    ("errors", "Errors"),
)


_TYPOGRAPHY = str.maketrans(
    {
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2026": "...",
        "\u00a0": " ",
    }
)


def _say(text: str = "") -> None:
    """Print text even when the Windows console cannot encode some characters."""
    encoding = sys.stdout.encoding or "utf-8"
    plain = text.translate(_TYPOGRAPHY)
    safe = plain.encode(encoding, errors="replace").decode(encoding, errors="replace")
    print(safe)


def _print_summary(log_path: Path) -> None:
    summary = summarize_logs(log_path)
    for key, label in SUMMARY_LABELS:
        _say(f"{label}: {summary[key]}")


def _format_record(record: dict[str, Any]) -> str:
    parts = [
        str(record.get("time", "?")),
        str(record.get("level", "?")),
        str(record.get("event", "?")),
    ]
    if record.get("thread_id") is not None:
        parts.append(f"chat={record['thread_id']}")
    for key, value in record.items():
        if key in ("time", "level", "event", "thread_id"):
            continue
        rendered = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        parts.append(f"{key}={rendered}")
    return " | ".join(parts)


def _print_last(log_path: Path, last: int) -> None:
    records = read_events(log_path, limit=last)
    if not records:
        _say(f"No log entries to show ({log_path}).")
        return
    for record in records:
        _say(_format_record(record))


def _tool_steps(message: AIMessage) -> list[str]:
    lines: list[str] = []
    for call in message.tool_calls or []:
        name = call.get("name", "tool")
        args = json.dumps(call.get("args", {}), ensure_ascii=False)
        lines.append(f"  [tool] {name} {args}")
    return lines


def _interrupt_actions(chunk: dict[str, Any]) -> list[dict[str, Any]]:
    interrupts = chunk.get("__interrupt__")
    if not interrupts:
        return []
    actions: list[dict[str, Any]] = []
    for item in interrupts:
        value = getattr(item, "value", None)
        if isinstance(value, dict):
            actions.extend(value.get("action_requests", []) or [])
    return actions


def _collect_stream(
    agent: Any,
    payload: Any,
    config: dict[str, Any],
    print_fn: Callable[[str], None],
    seen_tool_ids: set[str],
) -> tuple[str, list[dict[str, Any]]]:
    """Print tool steps, collect the latest reply and any approval requests."""
    reply = ""
    actions: list[dict[str, Any]] = []
    for chunk in agent.stream(payload, config=config, stream_mode="updates"):
        if not isinstance(chunk, dict):
            continue
        requested = _interrupt_actions(chunk)
        if requested:
            actions.extend(requested)
            continue
        for update in chunk.values():
            if not isinstance(update, dict):
                continue
            for message in update.get("messages", []) or []:
                if not isinstance(message, AIMessage):
                    continue
                if message.tool_calls:
                    marker = message.id or json.dumps(message.tool_calls, sort_keys=True)
                    if marker in seen_tool_ids:
                        continue
                    seen_tool_ids.add(marker)
                    for line in _tool_steps(message):
                        print_fn(line)
                else:
                    reply_text = _message_text(message)
                    if reply_text:
                        reply = reply_text
    return reply, actions


def _ask_decision(
    action: dict[str, Any],
    input_fn: Callable[[str], str],
    print_fn: Callable[[str], None],
) -> dict[str, Any]:
    """Show one refund request to staff and read approve, or reject with a reason."""
    name = action.get("name", "tool")
    args = action.get("args", {})
    print_fn(f"  [approval] {name} {json.dumps(args, ensure_ascii=False)}")
    while True:
        try:
            answer = input_fn("Staff: approve or reject <reason>: ")
        except (EOFError, KeyboardInterrupt):
            print_fn("No staff decision: the refund was rejected.")
            return {"type": "reject", "message": "no staff decision"}
        text = answer.strip()
        if not text:
            continue
        word, _, rest = text.partition(" ")
        first = word.casefold()
        reason = rest.strip(" :-")
        if first in ("approve", "a", "yes", "y"):
            return {"type": "approve"}
        if first in ("reject", "r", "no", "n"):
            if not reason and first in ("reject", "r"):
                try:
                    reason = input_fn("Reason for rejection: ").strip()
                except (EOFError, KeyboardInterrupt):
                    reason = ""
            return {"type": "reject", "message": reason or "rejected by staff"}
        print_fn("Please type 'approve' or 'reject <reason>'.")


def _stream_turn(
    agent: Any,
    text: str,
    thread_id: str,
    input_fn: Callable[[str], str],
    print_fn: Callable[[str], None],
) -> str:
    """Run one message, asking staff about refunds, and return the final reply."""
    config = {"configurable": {"thread_id": thread_id}}
    payload: Any = {"messages": [HumanMessage(content=text)]}
    seen_tool_ids: set[str] = set()
    while True:
        reply, actions = _collect_stream(
            agent, payload, config, print_fn, seen_tool_ids
        )
        if not actions:
            return reply
        decisions = [_ask_decision(action, input_fn, print_fn) for action in actions]
        payload = Command(resume={"decisions": decisions})


def run_chat(
    agent: Any,
    *,
    log_path: str | Path | None = None,
    input_fn: Callable[[str], str] = input,
    print_fn: Callable[[str], None] = print,
) -> None:
    """Run the staff chat loop: `new` starts a fresh chat, `exit` stops."""
    log_file = Path(log_path) if log_path is not None else None
    thread_id = uuid4().hex
    print_fn("QuickBasket support copilot. Type 'new' for a new chat, 'exit' to stop.")
    while True:
        try:
            raw = input_fn("You: ")
        except (EOFError, KeyboardInterrupt):
            break
        text = raw.strip()
        if not text:
            continue
        command = text.lower()
        if command == "exit":
            print_fn("Goodbye.")
            break
        if command == "new":
            thread_id = uuid4().hex
            print_fn("Started a new chat.")
            continue
        try:
            reply = _stream_turn(agent, text, thread_id, input_fn, print_fn)
        except Exception as error:
            if log_file is not None:
                log_event(
                    log_file,
                    "error",
                    level="ERROR",
                    thread_id=thread_id,
                    where="model",
                    error=f"{type(error).__name__}: {error}",
                )
                log_event(
                    log_file,
                    "message_out",
                    thread_id=thread_id,
                    text=APOLOGY,
                )
            print_fn(f"Copilot: {APOLOGY}")
            continue
        print_fn(f"Copilot: {reply}")


def _chat_command(log_path: Path) -> int:
    try:
        model = get_model()
        store = Store()
    except RuntimeError as error:
        print(f"Error: {error}")
        return 1
    agent = build_agent(model, store, log_path=log_path)
    run_chat(agent, log_path=log_path, print_fn=_say)
    return 0


def _triage_command(message: str) -> int:
    try:
        model = get_model()
    except RuntimeError as error:
        print(f"Error: {error}")
        return 1
    result = triage_message(message, model)
    _say(f"Category: {result.category}")
    _say(f"Priority: {result.priority}")
    _say(f"Language: {result.language}")
    _say(f"Order: {result.order_id or 'none'}")
    _say(f"Needs human: {'yes' if result.needs_human else 'no'}")
    _say(f"Summary: {result.summary}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m copilot.cli",
        description="QuickBasket support copilot commands.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    chat_parser = commands.add_parser("chat", help="Chat with the support copilot.")
    chat_parser.add_argument(
        "--log", default=DEFAULT_LOG_PATH, help="Where to write the JSON Lines log."
    )

    logs_parser = commands.add_parser("logs", help="Show the log summary or last lines.")
    logs_parser.add_argument(
        "--log", default=DEFAULT_LOG_PATH, help="Which log file to read."
    )
    logs_parser.add_argument(
        "--last",
        type=int,
        default=None,
        metavar="N",
        help="Show the last N log lines in a readable form instead of the summary.",
    )

    triage_parser = commands.add_parser(
        "triage", help="Triage one customer message (category, priority, language)."
    )
    triage_parser.add_argument("message", help="The customer message to triage.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "logs":
        log_path = Path(args.log)
        if args.last is None:
            _print_summary(log_path)
        else:
            _print_last(log_path, args.last)
        return 0
    if args.command == "chat":
        return _chat_command(Path(args.log))
    if args.command == "triage":
        return _triage_command(args.message)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
