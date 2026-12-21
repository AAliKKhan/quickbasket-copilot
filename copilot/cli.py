"""Terminal commands for QuickBasket support staff: chat and logs."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage
from langgraph.types import Command

from copilot.agent import build_agent
from copilot.config import get_embeddings, get_model, get_vector_client
from copilot.knowledge import build_index
from copilot.logs import log_event, read_events, summarize_logs
from copilot.service import APOLOGY, collect_stream
from copilot.store import Store, configured_db_path
from copilot.tickets import (
    TicketDesk,
    approve_refund_ticket,
    reject_refund_ticket,
    reply_timing,
)
from copilot.triage import triage_message

DEFAULT_LOG_PATH = "logs/copilot.jsonl"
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
        reply, actions = collect_stream(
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
        store = Store(db_path=configured_db_path())
    except RuntimeError as error:
        print(f"Error: {error}")
        return 1
    agent = build_agent(model, store, log_path=log_path)
    run_chat(agent, log_path=log_path, print_fn=_say)
    return 0


def _staff_error(error: object) -> int:
    _say(f"Error: {error}")
    return 1


def _staff_tickets_command(desk: TicketDesk) -> int:
    tickets = desk.open_tickets()
    if not tickets:
        _say("No open tickets.")
        return 0
    for ticket in tickets:
        order = ticket.get("order_id") or "-"
        timing = reply_timing(ticket)
        target = (
            f"{timing['reply_target_hours']}h"
            if timing["reply_target_hours"] is not None
            else "-"
        )
        due = timing["reply_due_at"] or "-"
        overdue = "yes" if timing["overdue"] else "no"
        _say(
            f"{ticket['ticket_id']} | {ticket['priority']} | {ticket['status']} | "
            f"{ticket['category']} | {ticket['customer_id']} | order: {order} | "
            f"reply target: {target} | reply due: {due} | overdue: {overdue} | "
            f"{ticket['summary']}"
        )
    return 0


def _staff_ticket_command(desk: TicketDesk, ticket_id: str) -> int:
    ticket = desk.get(ticket_id)
    if ticket is None:
        _say(f"Ticket '{ticket_id}' was not found.")
        return 1
    for key, value in {**ticket, **reply_timing(ticket)}.items():
        rendered = "None" if value is None else str(value)
        _say(f"{key}: {rendered}")
    return 0


def _staff_reply_command(desk: TicketDesk, ticket_id: str, text: str) -> int:
    result = desk.reply(ticket_id, text)
    if not result.get("ok"):
        return _staff_error(result.get("error", "The reply could not be saved."))
    ticket = desk.get(ticket_id)
    status = ticket["status"] if ticket is not None else "waiting_on_customer"
    _say(f"Ticket {ticket_id} replied. Status: {status}.")
    return 0


def _staff_status_command(desk: TicketDesk, ticket_id: str, status: str) -> int:
    result = desk.set_status(ticket_id, status)
    if not result.get("ok"):
        return _staff_error(result.get("error", "The status could not be changed."))
    _say(f"Ticket {ticket_id} status: {status}.")
    return 0


def _staff_approve_command(desk: TicketDesk, ticket_id: str) -> int:
    try:
        store = Store(db_path=configured_db_path())
    except RuntimeError as error:
        return _staff_error(error)
    result = approve_refund_ticket(desk, store, ticket_id)
    if not result.get("ok"):
        return _staff_error(result.get("error", "The refund could not be paid."))
    _say(
        f"Refund {result['refund_id']} paid: {result['amount']}. "
        f"Ticket {ticket_id} is resolved."
    )
    return 0


def _staff_reject_command(desk: TicketDesk, ticket_id: str, reason: str) -> int:
    result = reject_refund_ticket(desk, ticket_id, reason)
    if not result.get("ok"):
        return _staff_error(result.get("error", "The refund ticket was not rejected."))
    _say(f"Ticket {ticket_id} rejected and resolved: {reason}")
    return 0


def _staff_command(args: argparse.Namespace) -> int:
    load_dotenv()
    try:
        desk = TicketDesk(configured_db_path())
    except Exception as error:
        return _staff_error(error)
    action = args.staff_command
    if action == "tickets":
        return _staff_tickets_command(desk)
    if action == "ticket":
        return _staff_ticket_command(desk, args.ticket_id)
    if action == "reply":
        return _staff_reply_command(desk, args.ticket_id, " ".join(args.text))
    if action == "status":
        return _staff_status_command(desk, args.ticket_id, args.status)
    if action == "approve":
        return _staff_approve_command(desk, args.ticket_id)
    if action == "reject":
        return _staff_reject_command(desk, args.ticket_id, " ".join(args.reason))
    return 2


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


def _rebuild_index_command() -> int:
    client: Any = None
    try:
        embeddings = get_embeddings()
        client = get_vector_client()
        collection = (
            os.getenv("QDRANT_COLLECTION", "quickbasket_help").strip()
            or "quickbasket_help"
        )
        result = build_index(client, embeddings, collection=collection)
    except Exception as error:
        print(f"Error: {error}")
        return 1
    finally:
        close = getattr(client, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass
    _say(
        f"Help center index rebuilt: {result['pages']} pages, "
        f"{result['chunks']} chunks."
    )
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

    commands.add_parser(
        "rebuild-index",
        help="Rebuild the help center search index from data/help.",
    )

    staff_parser = commands.add_parser(
        "staff", help="Work the customer ticket desk."
    )
    staff_commands = staff_parser.add_subparsers(
        dest="staff_command", required=True
    )
    staff_commands.add_parser("tickets", help="List open tickets.")
    show_parser = staff_commands.add_parser("ticket", help="Show one ticket.")
    show_parser.add_argument("ticket_id", help="Ticket number, like T-0001.")
    reply_parser = staff_commands.add_parser("reply", help="Reply to a ticket.")
    reply_parser.add_argument("ticket_id", help="Ticket number, like T-0001.")
    reply_parser.add_argument("text", nargs="+", help="Reply text for the customer.")
    status_parser = staff_commands.add_parser(
        "status", help="Change a ticket's status."
    )
    status_parser.add_argument("ticket_id", help="Ticket number, like T-0001.")
    status_parser.add_argument("status", help="The new ticket status.")
    approve_parser = staff_commands.add_parser(
        "approve", help="Approve and pay a refund ticket."
    )
    approve_parser.add_argument("ticket_id", help="Refund ticket number.")
    reject_parser = staff_commands.add_parser(
        "reject", help="Reject a refund ticket with a reason."
    )
    reject_parser.add_argument("ticket_id", help="Refund ticket number.")
    reject_parser.add_argument("reason", nargs="+", help="Why it was rejected.")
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
    if args.command == "rebuild-index":
        return _rebuild_index_command()
    if args.command == "staff":
        return _staff_command(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
