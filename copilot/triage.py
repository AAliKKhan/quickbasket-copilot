"""Ticket triage: structured AI answer plus plain-Python rules (R19 to R23)."""

from __future__ import annotations

import re
from typing import Any, Literal

from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from copilot.store import normalize_order_id

TicketCategory = Literal[
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
]
TicketPriority = Literal["low", "normal", "high", "urgent"]
TicketLanguage = Literal["english", "urdu", "roman_urdu", "mixed"]

SAFETY_WORDS = (
    "fire",
    "smoke",
    "spark",
    "sparks",
    "shock",
    "burn",
    "burnt",
    "poison",
    "poisoning",
    "vomit",
    "vomiting",
    "sick",
    "hospital",
    "aag",
    "dhuan",
    "dhuaan",
    "bimar",
    "bimaar",
    "ulti",
)
LEGAL_WORDS = (
    "lawyer",
    "wakeel",
    "court",
    "police",
    "legal",
    "viral",
    "social media",
    "facebook",
    "tiktok",
)
PRIORITY_ORDER = ("low", "normal", "high", "urgent")
SUMMARY_LIMIT = 120
_MESSAGE_ORDER_RE = re.compile(
    r"(?<![A-Za-z0-9])#?\s*[Qq][Bb][\s\-]?(\d{4})(?!\d)"
)


def _word_pattern(words: tuple[str, ...]) -> re.Pattern[str]:
    parts = [
        r"\s+".join(re.escape(part) for part in phrase.split())
        for phrase in words
    ]
    return re.compile(
        r"(?<!\w)(?:" + "|".join(parts) + r")(?!\w)",
        re.IGNORECASE,
    )


_SAFETY_RE = _word_pattern(SAFETY_WORDS)
_LEGAL_RE = _word_pattern(LEGAL_WORDS)


class TicketTriage(BaseModel):
    """The triage answer shape (R19): category, priority, language, order, summary, human."""

    category: TicketCategory
    priority: TicketPriority
    language: TicketLanguage
    order_id: str | None = None
    summary: str
    needs_human: bool = False


def _order_id_from_text(text: str) -> str | None:
    match = _MESSAGE_ORDER_RE.search(text)
    if match is None:
        return None
    return normalize_order_id(f"QB-{match.group(1)}")


def _at_least(current: str, minimum: str) -> str:
    if PRIORITY_ORDER.index(current) >= PRIORITY_ORDER.index(minimum):
        return current
    return minimum


def apply_priority_rules(triage: TicketTriage, text: str) -> TicketTriage:
    """Fix the order ID, safety/legal priority and summary with plain Python (R20 to R23)."""
    message = text if isinstance(text, str) else ""
    order_id = (
        normalize_order_id(triage.order_id)
        if isinstance(triage.order_id, str)
        else None
    )
    if order_id is None:
        order_id = _order_id_from_text(message)

    priority = triage.priority
    needs_human = triage.needs_human
    if _SAFETY_RE.search(message):
        priority = "urgent"
        needs_human = True
    elif _LEGAL_RE.search(message):
        priority = _at_least(priority, "high")
        needs_human = True

    summary = " ".join((triage.summary or "").split())[:SUMMARY_LIMIT]
    return triage.model_copy(
        update={
            "order_id": order_id,
            "priority": priority,
            "needs_human": needs_human,
            "summary": summary,
        }
    )


def triage_message(text: str, model: Any) -> TicketTriage:
    """Ask the model once for a TicketTriage, then apply the plain-Python rules."""
    messages = [HumanMessage(content=text)]
    structured = model.with_structured_output(TicketTriage)
    try:
        raw = structured.invoke(messages)
    except Exception as error:
        if isinstance(error, (AssertionError, TypeError)):
            raise
        raw = model.with_structured_output(
            TicketTriage, method="json_schema"
        ).invoke(messages)
    if isinstance(raw, dict):
        raw = TicketTriage(**raw)
    if not isinstance(raw, TicketTriage):
        raise TypeError(
            f"Expected a TicketTriage result, got {type(raw).__name__}."
        )
    return apply_priority_rules(raw, text)
