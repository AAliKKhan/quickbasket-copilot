"""Customer ticket desk seam: reasons, status moves, handover detection and storage."""

from __future__ import annotations

import re
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from copilot.safety import mask_pii
from copilot.store import Store, normalize_order_id
from copilot.triage import LEGAL_WORDS, PRIORITY_ORDER, SAFETY_WORDS

REASONS: dict[str, str] = {
    "not_found": "normal",
    "asked_for_human": "normal",
    "refund_review": "high",
    "safety": "urgent",
    "legal": "high",
    "chat_flagged": "high",
    "tool_error": "normal",
}

STATUSES: tuple[str, ...] = (
    "open",
    "in_progress",
    "waiting_on_customer",
    "resolved",
    "closed",
)

MOVES: dict[str, set[str]] = {
    "open": {"in_progress", "waiting_on_customer", "resolved"},
    "in_progress": {"waiting_on_customer", "resolved"},
    "waiting_on_customer": {"in_progress", "resolved"},
    "resolved": {"closed", "in_progress"},
    "closed": set(),
}

REPLY_TARGET_HOURS: dict[str, int] = {
    "urgent": 1,
    "high": 4,
    "normal": 24,
    "low": 48,
}

_CATEGORIES: tuple[str, ...] = (
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
)
_ASKED_FOR_HUMAN_WORDS: tuple[str, ...] = (
    "human",
    "real person",
    "talk to someone",
    "talk to a person",
    "customer care",
    "manager",
    "agent se baat",
    "insaan se baat",
    "kisi se baat",
    "banday se baat",
)
_SUMMARY_LIMIT = 200
_CHAT_SUMMARY_LIMIT = 500
_TICKET_ID_RE = re.compile(r"^\s*#?\s*[Tt][\s\-]?(\d{4})\s*$")


def _phrase_pattern(words: tuple[str, ...]) -> re.Pattern[str]:
    parts = [
        r"\s+".join(re.escape(part) for part in phrase.split())
        for phrase in words
    ]
    return re.compile(
        r"(?<!\w)(?:" + "|".join(parts) + r")(?!\w)",
        re.IGNORECASE,
    )


_SAFETY_RE = _phrase_pattern(SAFETY_WORDS)
_LEGAL_RE = _phrase_pattern(LEGAL_WORDS)
_ASKED_RE = _phrase_pattern(_ASKED_FOR_HUMAN_WORDS)


def detect_handover(text: str) -> str | None:
    """Return safety, legal or asked_for_human (in that order), or None."""
    if not isinstance(text, str) or not text.strip():
        return None
    if _SAFETY_RE.search(text):
        return "safety"
    if _LEGAL_RE.search(text):
        return "legal"
    if _ASKED_RE.search(text):
        return "asked_for_human"
    return None


def _normalize_ticket_id(ticket_id: str) -> str | None:
    if not isinstance(ticket_id, str):
        return None
    match = _TICKET_ID_RE.match(ticket_id)
    if match is None:
        return None
    return f"T-{match.group(1)}"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _now_datetime() -> datetime:
    return datetime.fromisoformat(_now())


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def reply_target_hours(priority: str) -> int | None:
    return REPLY_TARGET_HOURS.get(priority)


def reply_due_at(ticket: dict[str, Any]) -> datetime | None:
    created = _parse_timestamp(ticket.get("created_at"))
    hours = reply_target_hours(str(ticket.get("priority", "")))
    if created is None or hours is None:
        return None
    return created + timedelta(hours=hours)


def _comparable_times(first: datetime, second: datetime) -> tuple[datetime, datetime]:
    if first.tzinfo is None and second.tzinfo is not None:
        return first, second.astimezone().replace(tzinfo=None)
    if first.tzinfo is not None and second.tzinfo is None:
        return first, second.replace(tzinfo=first.tzinfo)
    return first, second


def is_overdue(ticket: dict[str, Any], now: datetime | None = None) -> bool:
    if ticket.get("status") not in ("open", "in_progress"):
        return False
    if ticket.get("staff_reply"):
        return False
    due = reply_due_at(ticket)
    if due is None:
        return False
    current = now if now is not None else _now_datetime()
    current, due = _comparable_times(current, due)
    return current >= due


def reply_timing(
    ticket: dict[str, Any], now: datetime | None = None
) -> dict[str, Any]:
    due = reply_due_at(ticket)
    return {
        "reply_target_hours": reply_target_hours(str(ticket.get("priority", ""))),
        "reply_due_at": due.isoformat(timespec="seconds") if due is not None else None,
        "overdue": is_overdue(ticket, now),
    }


def _priority_index(priority: str) -> int:
    if priority in PRIORITY_ORDER:
        return PRIORITY_ORDER.index(priority)
    return -1


def _higher_priority(first: str, second: str) -> str:
    if PRIORITY_ORDER.index(first) >= PRIORITY_ORDER.index(second):
        return first
    return second


def _is_open(ticket: dict[str, Any]) -> bool:
    return ticket["status"] not in ("resolved", "closed")


class TicketDesk:
    """The SQLite-backed ticket desk for customer handovers and staff work."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._tickets: dict[str, dict[str, Any]] = {}
        self._next_ticket = 1
        self._db = sqlite3.connect(self.db_path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._create_schema()
        self._load_tickets()

    def _create_schema(self) -> None:
        with self._db:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS tickets ("
                "ticket_id TEXT PRIMARY KEY, number INTEGER NOT NULL, "
                "customer_id TEXT NOT NULL, order_id TEXT, "
                "category TEXT NOT NULL, priority TEXT NOT NULL, "
                "status TEXT NOT NULL, reason TEXT NOT NULL, "
                "summary TEXT NOT NULL, chat_summary TEXT NOT NULL, "
                "created_at TEXT NOT NULL, updated_at TEXT NOT NULL, "
                "staff_reply TEXT, internal_note TEXT NOT NULL, "
                "language TEXT, needs_human INTEGER NOT NULL, "
                "sku TEXT, amount INTEGER, refund_reason TEXT)"
            )

    def _load_tickets(self) -> None:
        rows = self._db.execute("SELECT * FROM tickets ORDER BY number").fetchall()
        highest = 0
        for row in rows:
            ticket = self._ticket_from_row(row)
            self._tickets[ticket["ticket_id"]] = ticket
            highest = max(highest, int(row["number"]))
        self._next_ticket = highest + 1

    def _ticket_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        ticket: dict[str, Any] = {
            "ticket_id": row["ticket_id"],
            "customer_id": row["customer_id"],
            "order_id": row["order_id"],
            "category": row["category"],
            "priority": row["priority"],
            "status": row["status"],
            "reason": row["reason"],
            "summary": row["summary"],
            "chat_summary": row["chat_summary"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "staff_reply": row["staff_reply"],
            "internal_note": row["internal_note"],
            "language": row["language"],
            "needs_human": bool(row["needs_human"]),
        }
        if row["sku"] is not None:
            ticket["sku"] = row["sku"]
            ticket["amount"] = int(row["amount"] or 0)
            ticket["refund_reason"] = row["refund_reason"] or ""
        return ticket

    def _save_ticket(self, ticket: dict[str, Any]) -> None:
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO tickets ("
                "ticket_id, number, customer_id, order_id, category, priority, "
                "status, reason, summary, chat_summary, created_at, updated_at, "
                "staff_reply, internal_note, language, needs_human, "
                "sku, amount, refund_reason"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    ticket["ticket_id"],
                    int(ticket["ticket_id"].split("-", 1)[1]),
                    ticket["customer_id"],
                    ticket["order_id"],
                    ticket["category"],
                    ticket["priority"],
                    ticket["status"],
                    ticket["reason"],
                    ticket["summary"],
                    ticket["chat_summary"],
                    ticket["created_at"],
                    ticket["updated_at"],
                    ticket["staff_reply"],
                    ticket["internal_note"],
                    ticket["language"],
                    int(bool(ticket["needs_human"])),
                    ticket.get("sku"),
                    ticket.get("amount"),
                    ticket.get("refund_reason"),
                ),
            )

    def create(
        self,
        customer_id: str,
        reason: str,
        summary: str,
        category: str = "other",
        priority: str | None = None,
        order_id: str | None = None,
        chat_summary: str = "",
        refund: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if not isinstance(customer_id, str) or not customer_id.strip():
                return {"ok": False, "error": "Customer ID is required."}
            if reason not in REASONS:
                return {
                    "ok": False,
                    "error": "Reason must be one of: " + ", ".join(REASONS) + ".",
                }
            text = " ".join(summary.split()) if isinstance(summary, str) else ""
            if not 1 <= len(text) <= _SUMMARY_LIMIT:
                return {
                    "ok": False,
                    "error": "Ticket summary must be 1 to 200 characters.",
                }
            if category not in _CATEGORIES:
                return {
                    "ok": False,
                    "error": "Category must be one of: "
                    + ", ".join(_CATEGORIES)
                    + ".",
                }
            if priority is not None and priority not in PRIORITY_ORDER:
                return {
                    "ok": False,
                    "error": "Priority must be one of: "
                    + ", ".join(PRIORITY_ORDER)
                    + ".",
                }
            final_priority = _higher_priority(
                REASONS[reason],
                priority if priority is not None else REASONS[reason],
            )
            linked_order: str | None = None
            if order_id is not None and str(order_id).strip() != "":
                linked_order = normalize_order_id(str(order_id))
                if linked_order is None:
                    return {
                        "ok": False,
                        "error": f"Order '{order_id}' was not found.",
                    }
            customer = customer_id.strip()
            existing = self._find_duplicate(customer, reason, linked_order)
            if existing is not None:
                self.add_note(existing["ticket_id"], f"Customer followed up: {text}")
                return {
                    "ok": True,
                    "ticket_id": existing["ticket_id"],
                    "status": existing["status"],
                    "existing": True,
                }
            refund_fields: dict[str, Any] = {}
            if refund:
                try:
                    refund_amount = int(refund.get("amount", 0))
                except (TypeError, ValueError):
                    return {
                        "ok": False,
                        "error": "Refund amount must be a number.",
                    }
                refund_fields = {
                    "sku": str(refund.get("sku", "")).strip().upper(),
                    "amount": refund_amount,
                    "refund_reason": str(refund.get("refund_reason", "")),
                }
            now = _now()
            ticket: dict[str, Any] = {
                "ticket_id": f"T-{self._next_ticket:04d}",
                "customer_id": customer,
                "order_id": linked_order,
                "category": category,
                "priority": final_priority,
                "status": "open",
                "reason": reason,
                "summary": text,
                "chat_summary": mask_pii(str(chat_summary or ""))[
                    :_CHAT_SUMMARY_LIMIT
                ],
                "created_at": now,
                "updated_at": now,
                "staff_reply": None,
                "internal_note": "",
                "language": None,
                "needs_human": False,
                **refund_fields,
            }
            self._save_ticket(ticket)
            self._tickets[ticket["ticket_id"]] = ticket
            self._next_ticket += 1
            return {
                "ok": True,
                "ticket_id": ticket["ticket_id"],
                "status": ticket["status"],
                "existing": False,
            }

    def _find_duplicate(
        self, customer_id: str, reason: str, order_id: str | None
    ) -> dict[str, Any] | None:
        for ticket in self._tickets.values():
            if ticket["customer_id"] != customer_id or not _is_open(ticket):
                continue
            if order_id is not None and ticket["order_id"] == order_id:
                return ticket
            if (
                order_id is None
                and ticket["order_id"] is None
                and ticket["reason"] == reason
            ):
                return ticket
        return None

    def get(self, ticket_id: str) -> dict[str, Any] | None:
        normalized = _normalize_ticket_id(ticket_id)
        if normalized is None:
            return None
        with self._lock:
            ticket = self._tickets.get(normalized)
            return dict(ticket) if ticket is not None else None

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        customer = str(customer_id).strip()
        with self._lock:
            return [
                {
                    "ticket_id": ticket["ticket_id"],
                    "status": ticket["status"],
                    "summary": ticket["summary"],
                    "order_id": ticket["order_id"],
                    "staff_reply": ticket["staff_reply"],
                }
                for ticket in self._tickets.values()
                if ticket["customer_id"] == customer
            ]

    def open_tickets(self, now: datetime | None = None) -> list[dict[str, Any]]:
        with self._lock:
            open_list = [
                ticket for ticket in self._tickets.values() if _is_open(ticket)
            ]
            open_list.sort(
                key=lambda ticket: (
                    0 if is_overdue(ticket, now) else 1,
                    -_priority_index(ticket["priority"]),
                    ticket["ticket_id"],
                )
            )
            return [dict(ticket) for ticket in open_list]

    def add_note(self, ticket_id: str, text: str) -> dict[str, Any]:
        with self._lock:
            normalized = _normalize_ticket_id(ticket_id)
            ticket = self._tickets.get(normalized) if normalized else None
            if ticket is None:
                return {"ok": False, "error": f"Ticket '{ticket_id}' was not found."}
            note = mask_pii(str(text))
            current = ticket.get("internal_note") or ""
            ticket["internal_note"] = f"{current}\n{note}".strip()
            ticket["updated_at"] = _now()
            self._save_ticket(ticket)
            return {"ok": True}

    def reply(self, ticket_id: str, text: str) -> dict[str, Any]:
        with self._lock:
            normalized = _normalize_ticket_id(ticket_id)
            ticket = self._tickets.get(normalized) if normalized else None
            if ticket is None:
                return {"ok": False, "error": f"Ticket '{ticket_id}' was not found."}
            ticket["staff_reply"] = str(text).strip()
            ticket["status"] = "waiting_on_customer"
            ticket["updated_at"] = _now()
            self._save_ticket(ticket)
            return {"ok": True}

    def set_status(self, ticket_id: str, status: str) -> dict[str, Any]:
        with self._lock:
            normalized = _normalize_ticket_id(ticket_id)
            ticket = self._tickets.get(normalized) if normalized else None
            if ticket is None:
                return {"ok": False, "error": f"Ticket '{ticket_id}' was not found."}
            if status not in STATUSES:
                return {
                    "ok": False,
                    "error": "Status must be one of: " + ", ".join(STATUSES) + ".",
                }
            if status not in MOVES[ticket["status"]]:
                return {
                    "ok": False,
                    "error": (
                        f"Ticket {ticket['ticket_id']} cannot move from "
                        f"'{ticket['status']}' to '{status}'."
                    ),
                }
            ticket["status"] = status
            ticket["updated_at"] = _now()
            self._save_ticket(ticket)
            return {"ok": True}

    def set_triage(
        self, ticket_id: str, language: str | None, needs_human: bool
    ) -> dict[str, Any]:
        with self._lock:
            normalized = _normalize_ticket_id(ticket_id)
            ticket = self._tickets.get(normalized) if normalized else None
            if ticket is None:
                return {"ok": False, "error": f"Ticket '{ticket_id}' was not found."}
            ticket["language"] = language
            ticket["needs_human"] = bool(needs_human)
            ticket["updated_at"] = _now()
            self._save_ticket(ticket)
            return {"ok": True}


def _refund_ticket_for_staff(
    desk: TicketDesk, ticket_id: str
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    ticket = desk.get(ticket_id)
    if ticket is None:
        return None, {"ok": False, "error": f"Ticket '{ticket_id}' was not found."}
    if ticket.get("reason") != "refund_review" or "sku" not in ticket:
        return None, {
            "ok": False,
            "error": f"Ticket {ticket['ticket_id']} is not a refund ticket.",
        }
    if not _is_open(ticket):
        return None, {
            "ok": False,
            "error": (
                f"Ticket {ticket['ticket_id']} is already {ticket['status']}."
            ),
        }
    return ticket, None


def approve_refund_ticket(
    desk: TicketDesk, store: Store, ticket_id: str
) -> dict[str, Any]:
    ticket, error = _refund_ticket_for_staff(desk, ticket_id)
    if error is not None or ticket is None:
        return error or {"ok": False, "error": "The refund ticket was not found."}
    issued = store.issue_refund(
        ticket.get("order_id") or "",
        str(ticket.get("sku", "")),
        str(ticket.get("refund_reason", "")),
    )
    if not issued.get("ok"):
        return {
            "ok": False,
            "error": issued.get("error", "The refund could not be paid."),
        }
    resolved = desk.set_status(ticket["ticket_id"], "resolved")
    if not resolved.get("ok"):
        return {
            "ok": False,
            "error": resolved.get("error", "The ticket could not be resolved."),
        }
    return {
        "ok": True,
        "refund_id": issued.get("refund_id"),
        "amount": issued.get("amount"),
    }


def reject_refund_ticket(
    desk: TicketDesk, ticket_id: str, reason: str
) -> dict[str, Any]:
    ticket, error = _refund_ticket_for_staff(desk, ticket_id)
    if error is not None or ticket is None:
        return error or {"ok": False, "error": "The refund ticket was not found."}
    text = reason.strip() if isinstance(reason, str) else ""
    if not text:
        return {"ok": False, "error": "A rejection reason is required."}
    replied = desk.reply(ticket["ticket_id"], f"Refund rejected: {text}")
    if not replied.get("ok"):
        return replied
    return desk.set_status(ticket["ticket_id"], "resolved")
