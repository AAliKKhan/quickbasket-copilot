"""Personal-data masking used everywhere text leaves the store."""

from __future__ import annotations

import re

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
