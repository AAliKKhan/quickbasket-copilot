"""Offline static tests for the extra customer interface polish."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT / "frontend"
TEMPLATES_DIR = ROOT / "templates"
FORBIDDEN_FRONTEND = (
    "localStorage",
    "sessionStorage",
    "innerHTML",
    "outerHTML",
    "insertAdjacentHTML",
    "document.write",
    "eval(",
    "new Function",
)


def _html() -> str:
    return (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")


def _styles() -> str:
    return (FRONTEND_DIR / "styles.css").read_text(encoding="utf-8")


def _script() -> str:
    return (FRONTEND_DIR / "app.js").read_text(encoding="utf-8")


def test_UI1_entry_screen_has_polished_cards_and_icons() -> None:
    html = _html()
    styles = _styles()

    for marker in (
        'class="entry-card entry-card-customer"',
        'class="entry-card entry-card-staff"',
        'class="entry-icon"',
        'class="entry-eyebrow"',
        'id="customer-entry"',
        'id="staff-entry"',
    ):
        assert marker in html, marker
    for marker in (".entry-card", ".entry-icon", ".entry-eyebrow", ":hover", "box-shadow"):
        assert marker in styles, marker


def test_UI2_login_screen_has_badge_and_clear_actions() -> None:
    html = _html()
    styles = _styles()

    for marker in (
        'class="login-head"',
        'class="login-identity"',
        'class="login-badge"',
        'id="customer-login-form"',
        'class="button button-primary button-wide"',
    ):
        assert marker in html, marker
    for marker in (".login-badge", ".login-head", ".field input:focus", ".button-wide"):
        assert marker in styles, marker


def test_UI3_chat_header_has_identity_status_and_hidden_id() -> None:
    html = _html()
    styles = _styles()

    for marker in (
        'class="chat-avatar"',
        'class="chat-status"',
        'class="chat-status-dot"',
        "Support copilot",
        'id="thread-id"',
        'hidden aria-hidden="true"',
        'id="my-tickets"',
        'id="talk-to-person"',
        'id="new-chat"',
        'id="customer-logout"',
    ):
        assert marker in html, marker
    for marker in (".chat-status", ".chat-status-dot", ".chat-identity"):
        assert marker in styles, marker


def test_UI4_chat_area_has_bubbles_composer_hint_and_tickets_styling() -> None:
    html = _html()
    styles = _styles()

    for marker in (
        'class="composer-hint"',
        "Enter to send",
        "Shift + Enter",
        'id="typing-status"',
        'id="my-tickets-panel"',
    ):
        assert marker in html, marker
    for marker in (
        ".message-user",
        ".message-copilot",
        ".message-text",
        ".typing-note",
        ".tickets-panel",
        ".ticket-card",
        ".composer-hint",
        ".composer-row textarea:focus",
    ):
        assert marker in styles, marker


def test_UI5_mobile_rules_cover_chat_and_composer() -> None:
    styles = _styles()
    mobile = styles[styles.index("@media (max-width: 760px)") :]

    for marker in (
        ".thread-actions",
        ".quick-prompts",
        ".composer-row",
        ".composer-row .button",
        ".messages",
    ):
        assert marker in mobile, marker
    assert "width: 100%" in mobile


def test_UI6_motion_is_subtle_and_disabled_for_reduced_motion() -> None:
    styles = _styles()
    reduced = styles[styles.index("@media (prefers-reduced-motion: reduce)") :]

    assert "@keyframes message-in" in styles
    assert "animation: message-in" in styles
    assert ".message" in reduced
    assert "animation: none" in reduced
    assert "transition: none" in reduced


def test_UI7_existing_markers_and_safe_frontend_remain() -> None:
    html = _html()
    script = _script()

    for marker in (
        'id="entry-screen"',
        'id="login-panel"',
        'id="chat-panel"',
        'id="message-input"',
        'id="send-button"',
        'id="thread-id"',
        'data-prompt="',
        'id="my-ticket-list"',
    ):
        assert marker in html, marker
    for marker in ("fillPrompt", "restoreSession", "sendMessage", "consumeChatStream"):
        assert marker in script, marker
    for forbidden in FORBIDDEN_FRONTEND:
        assert forbidden not in script, forbidden
