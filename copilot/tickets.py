"""Customer ticket desk seam: reasons, status moves, handover detection and storage."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from copilot.safety import mask_pii
from copilot.store import normalize_order_id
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


def _higher_priority(first: str, second: str) -> str:
    if PRIORITY_ORDER.index(first) >= PRIORITY_ORDER.index(second):
        return first
    return second


def _is_open(ticket: dict[str, Any]) -> bool:
    return ticket["status"] not in ("resolved", "closed")


class TicketDesk:
    """The Feature 5 in-memory ticket seam; Feature 6 replaces it with SQLite."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self._tickets: dict[str, dict[str, Any]] = {}
        self._next_ticket = 1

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
        if not isinstance(customer_id, str) or not customer_id.strip():
            return {"ok": False, "error": "Customer ID is required."}
        if reason not in REASONS:
            return {"ok": False, "error": "Reason must be one of: " + ", ".join(REASONS) + "."}
        text = " ".join(summary.split()) if isinstance(summary, str) else ""
        if not 1 <= len(text) <= _SUMMARY_LIMIT:
            return {"ok": False, "error": "Ticket summary must be 1 to 200 characters."}
        if category not in _CATEGORIES:
            return {
                "ok": False,
                "error": "Category must be one of: " + ", ".join(_CATEGORIES) + ".",
            }
        if priority is not None and priority not in PRIORITY_ORDER:
            return {
                "ok": False,
                "error": "Priority must be one of: " + ", ".join(PRIORITY_ORDER) + ".",
            }
        final_priority = _higher_priority(
            REASONS[reason], priority if priority is not None else REASONS[reason]
        )
        linked_order: str | None = None
        if order_id is not None and str(order_id).strip() != "":
            linked_order = normalize_order_id(str(order_id))
            if linked_order is None:
                return {"ok": False, "error": f"Order '{order_id}' was not found."}
        customer = customer_id.strip()
        existing = self._find_duplicate(customer, reason, linked_order)
        if existing is not None:
            self.add_note(
                existing["ticket_id"],
                f"Customer followed up: {text}",
            )
            return {
                "ok": True,
                "ticket_id": existing["ticket_id"],
                "status": existing["status"],
                "existing": True,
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
            "chat_summary": mask_pii(str(chat_summary or ""))[:_CHAT_SUMMARY_LIMIT],
            "created_at": now,
            "updated_at": now,
            "staff_reply": None,
            "internal_note": "",
            "language": None,
            "needs_human": False,
        }
        if refund:
            ticket["sku"] = str(refund.get("sku", "")).strip().upper()
            ticket["amount"] = int(refund.get("amount", 0))
            ticket["refund_reason"] = str(refund.get("refund_reason", ""))
        self._next_ticket += 1
        self._tickets[ticket["ticket_id"]] = ticket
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
        ticket = self._tickets.get(normalized)
        return dict(ticket) if ticket is not None else None

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        customer = str(customer_id).strip()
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

    def open_tickets(self) -> list[dict[str, Any]]:
        open_list = [
            ticket for ticket in self._tickets.values() if _is_open(ticket)
        ]
        open_list.sort(
            key=lambda ticket: (
                -PRIORITY_ORDER.index(ticket["priority"]),
                ticket["ticket_id"],
            )
        )
        return [dict(ticket) for ticket in open_list]

    def add_note(self, ticket_id: str, text: str) -> dict[str, Any]:
        normalized = _normalize_ticket_id(ticket_id)
        ticket = self._tickets.get(normalized) if normalized else None
        if ticket is None:
            return {"ok": False, "error": f"Ticket '{ticket_id}' was not found."}
        note = mask_pii(str(text))
        current = ticket.get("internal_note") or ""
        ticket["internal_note"] = f"{current}\n{note}".strip()
        ticket["updated_at"] = _now()
        return {"ok": True}

    def reply(self, ticket_id: str, text: str) -> dict[str, Any]:
        normalized = _normalize_ticket_id(ticket_id)
        ticket = self._tickets.get(normalized) if normalized else None
        if ticket is None:
            return {"ok": False, "error": f"Ticket '{ticket_id}' was not found."}
        ticket["staff_reply"] = str(text).strip()
        ticket["status"] = "waiting_on_customer"
        ticket["updated_at"] = _now()
        return {"ok": True}

    def set_status(self, ticket_id: str, status: str) -> dict[str, Any]:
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
        return {"ok": True}

    def set_triage(
        self, ticket_id: str, language: str | None, needs_human: bool
    ) -> dict[str, Any]:
        normalized = _normalize_ticket_id(ticket_id)
        ticket = self._tickets.get(normalized) if normalized else None
        if ticket is None:
            return {"ok": False, "error": f"Ticket '{ticket_id}' was not found."}
        ticket["language"] = language
        ticket["needs_human"] = bool(needs_human)
        ticket["updated_at"] = _now()
        return {"ok": True}
