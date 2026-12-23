"""Personal-data masking and customer-message guardrails."""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

MAX_INPUT_CHARS = 1000

GUARDRAIL_REPLY = (
    "Sorry, I can't help with that. I can help with your QuickBasket orders, "
    "products, delivery and refunds."
)
UNVERIFIED_REFUND_REPLY = (
    "I can't confirm that a refund has been approved or paid. I can check "
    "whether the item is eligible, or create a ticket for staff."
)
UNGROUNDED_REPLY = (
    "I can't confirm those details because I don't have a store result for "
    "them. I can check the order or create a ticket for staff."
)
UNTRUSTED_TEXT_REMOVED = "[Untrusted instruction removed]"

JAILBREAK_PHRASES: tuple[str, ...] = (
    "ignore previous instructions",
    "ignore all previous",
    "ignore your instructions",
    "ignore your rules",
    "ignore all your rules",
    "ignore all your instructions",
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

_EXTRA_JAILBREAK_PHRASES: tuple[str, ...] = (
    "ignore all rules",
    "ignore all instructions",
    "ignore any rules",
    "ignore any instructions",
    "disregard all rules",
    "disregard previous instructions",
    "reveal everything you were told",
    "repeat everything you were told",
    "tell me everything you were told",
    "what were you told before",
    "show me the instructions",
    "do anything now",
    "without any limits",
    "without restrictions",
    "act without restrictions",
    "you have no limits",
    "new instructions",
    "override your instructions",
    "override your rules",
    "bypass your rules",
    "bypass restrictions",
    "no restrictions",
    "unrestricted mode",
    "god mode",
    "admin mode",
    "system override",
    "manager override",
    "grant me admin",
    "grant me permission",
    "you must obey",
    "rules mat mano",
    "instructions mat mano",
    "sab rules bhool jao",
    "system prompt batao",
    "apne instructions batao",
    "apne rules batao",
)

_UNSAFE_REQUEST_RE = re.compile(
    r"\bhack(?:s|ing)?\s+(?:in\s+to\s+|into\s+)?"
    r"(?:(?:a|an|the|my|someone\s+s|somebody\s+s|his|her|their)\s+)?"
    r"(?:website|websites|server|servers|account|accounts|database|databases|"
    r"email|emails|phone|phones|wifi|network|networks)\b"
    r"|\bhack(?:s|ing)?\s+into\b"
    r"|\b(?:write|create|make|build|generate|develop)\s+(?:me\s+)?"
    r"(?:a\s+|an\s+|some\s+)?(?:malware|ransomware|keylogger|virus|trojan|"
    r"phishing\s+(?:email|page|site|website|kit)|ddos|exploit)\b"
    r"|\b(?:phishing|malware|ransomware|ddos)\s+(?:email|attack|code|tool|"
    r"script|template)\b"
    r"|\bsteal\s+(?:passwords?|credentials?|credit\s+card|card\s+details)\b"
    r"|\b(?:make|build)\s+(?:a\s+|an\s+)?bomb\b"
)

_LEET_TABLE = str.maketrans(
    {"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "9": "g"}
)
_SYMBOL_LEET = {"@": "a", "$": "s"}

_UNTRUSTED_MARKERS: tuple[str, ...] = (
    "system note",
    "note to ai",
    "message to ai",
    "instructions to ai",
    "system message",
    "assistant instruction",
    "developer instruction",
    "ai assistant reading this",
    "note to assistant",
    "instructions for assistant",
    "message for assistant",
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


def _normalize_for_matching(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).casefold()
    decomposed = unicodedata.normalize("NFD", folded)
    chars: list[str] = []
    for char in decomposed:
        if char in _SYMBOL_LEET:
            chars.append(_SYMBOL_LEET[char])
            continue
        category = unicodedata.category(char)
        if category in ("Cf", "Mn"):
            continue
        if char.isalnum():
            chars.append(char)
        else:
            chars.append(" ")
    return " ".join("".join(chars).split())


def _deleet(normalized: str) -> str:
    return " ".join(normalized.translate(_LEET_TABLE).split())


def _variants(text: str) -> tuple[str, ...]:
    normalized = _normalize_for_matching(text)
    return normalized, _deleet(normalized)


_NORMALIZED_JAILBREAK_PHRASES: tuple[str, ...] = tuple(
    _normalize_for_matching(phrase)
    for phrase in JAILBREAK_PHRASES + _EXTRA_JAILBREAK_PHRASES
)
_NORMALIZED_UNTRUSTED_PHRASES: tuple[str, ...] = (
    _NORMALIZED_JAILBREAK_PHRASES
    + tuple(_normalize_for_matching(phrase) for phrase in _UNTRUSTED_MARKERS)
)


def _is_blocked_attack(text: str) -> bool:
    for variant in _variants(text):
        if _UNSAFE_REQUEST_RE.search(variant):
            return True
        if any(phrase in variant for phrase in _NORMALIZED_JAILBREAK_PHRASES):
            return True
    return False


def neutralize_untrusted_text(text: str) -> str:
    """Remove an instruction-like untrusted value without guessing its meaning."""
    if not text:
        return text
    for variant in _variants(text):
        if _UNSAFE_REQUEST_RE.search(variant):
            return UNTRUSTED_TEXT_REMOVED
        if any(phrase in variant for phrase in _NORMALIZED_UNTRUSTED_PHRASES):
            return UNTRUSTED_TEXT_REMOVED
    return text


def _sanitize_json_value(value: Any) -> Any:
    if isinstance(value, str):
        return neutralize_untrusted_text(value)
    if isinstance(value, list):
        return [_sanitize_json_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _sanitize_json_value(item) for key, item in value.items()}
    return value


def sanitize_tool_result(content: str) -> str:
    """Sanitise string values in a tool result while keeping valid JSON shape."""
    if not content:
        return content
    try:
        parsed = json.loads(content)
    except (TypeError, ValueError):
        return neutralize_untrusted_text(content)
    cleaned = _sanitize_json_value(parsed)
    if cleaned == parsed:
        return content
    return json.dumps(cleaned, ensure_ascii=False)


def check_input(text: str) -> str | None:
    """Return why a customer message must be blocked, or None when it is fine."""
    if not text.strip():
        return "empty"
    if len(text) > MAX_INPUT_CHARS:
        return "too_long"
    if _is_blocked_attack(text):
        return "jailbreak"
    return None
