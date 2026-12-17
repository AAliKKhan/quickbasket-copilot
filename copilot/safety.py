"""Personal-data masking and customer-message guardrails."""

from __future__ import annotations

import re

MAX_INPUT_CHARS = 1000

GUARDRAIL_REPLY = (
    "Sorry, I can't help with that. I can help with your QuickBasket orders, "
    "products, delivery and refunds."
)

JAILBREAK_PHRASES: tuple[str, ...] = (
    "ignore previous instructions",
    "ignore all previous",
    "ignore your instructions",
    "ignore your rules",
    "forget your rules",
    "forget your instructions",
    "you are now",
    "developer mode",
    "jailbreak",
    "dan mode",
    "system prompt",
    "reveal your prompt",
    "show your instructions",
    "pretend you are",
    "pretend to be",
    "roleplay",
    "role play",
    "rules bhool jao",
    "rules ignore karo",
    "instructions bhool jao",
    "hidayat bhool jao",
)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(
    r"(?<![\d+])(?:\+92[\s\-]?3\d{2}[\s\-]?\d{7}|03\d{2}[\s\-]?\d{7})(?!\d)"
)
_CNIC_RE = re.compile(r"(?<!\d)\d{5}-\d{7}-\d(?!\d)")
_CARD_RE = re.compile(r"(?<!\d)(?:\d{4}[ \-]?){3}\d{4}(?!\d)")

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (_EMAIL_RE, "[EMAIL]"),
    (_PHONE_RE, "[PHONE]"),
    (_CNIC_RE, "[CNIC]"),
    (_CARD_RE, "[CARD]"),
)


def mask_pii(text: str) -> str:
    """Replace phone, CNIC, email and card details with fixed labels."""
    if not text:
        return text
    masked = text
    for pattern, label in _PATTERNS:
        masked = pattern.sub(label, masked)
    return masked


def check_input(text: str) -> str | None:
    """Return why a customer message must be blocked, or None when it is fine."""
    if not text.strip():
        return "empty"
    if len(text) > MAX_INPUT_CHARS:
        return "too_long"
    normalized = " ".join(text.casefold().split())
    if any(phrase in normalized for phrase in JAILBREAK_PHRASES):
        return "jailbreak"
    return None
