"""Offline served-page and browser-asset tests for the Phase 2 customer web chat."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from copilot.api import create_app
from copilot.store import Store

ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT / "frontend"
TEMPLATES_DIR = ROOT / "templates"


def _asset(name: str) -> str:
    return (FRONTEND_DIR / name).read_text(encoding="utf-8")


def _page(name: str) -> str:
    return (TEMPLATES_DIR / name).read_text(encoding="utf-8")


def _client(tmp_path: Path) -> TestClient:
    app = create_app(
        store=Store(today="2026-12-21"),
        log_path=tmp_path / "copilot.jsonl",
    )
    return TestClient(app)


def test_W1_login_screen_asks_for_id_and_last4_and_shows_errors(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.get("/")
        script_response = client.get("/static/app.js")

    assert response.status_code == 200
    assert script_response.status_code == 200
    html = response.text
    script = script_response.text

    assert 'id="customer-login-form"' in html
    assert 'id="customer-id-input"' in html
    assert 'id="last4-input"' in html
    assert 'for="customer-id-input"' in html
    assert 'for="last4-input"' in html
    assert "Customer ID" in html
    assert "last 4" in html.lower()
    assert 'role="alert"' in html
    assert 'fetch("/api/login"' in script
    assert "customer_id" in script
    assert "last4" in script
    assert "error.message" in script
    assert 'setLoginStatus(error.message' in script
    assert "showLogin" in script
    assert 'id="login-panel"' in html and "hidden" in html


def test_W2_chat_has_composer_disabled_send_and_typing_note(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        html = client.get("/").text
    script = _asset("app.js")

    for marker in (
        'id="chat-form"',
        'id="message-input"',
        'id="send-button"',
        'id="typing-status"',
        'id="messages"',
        'role="log"',
    ):
        assert marker in html, marker
    assert "typing..." in html
    assert 'fetch("/api/chat"' in script
    assert "sendButton.disabled" in script or "els.sendButton.disabled" in script
    assert "typingStatus" in script
    assert "typing..." in script
    assert "finally" in script
    assert "setSending(false)" in script


def test_W3_sources_render_under_each_answer_without_html() -> None:
    script = _asset("app.js")

    assert "appendSources" in script
    assert "Sources" in script
    assert ".sources" in script
    assert "message-sources" in script
    assert "createElement" in script
    assert "textContent" in script
    assert "innerHTML" not in script


def test_W4_ticket_number_and_status_render_in_chat() -> None:
    script = _asset("app.js")

    assert "appendTicket" in script
    assert "data.ticket" in script
    assert "ticket_id" in script
    assert "ticket.status" in script
    assert "message-ticket" in script
    assert "Ticket " in script


def test_W5_my_tickets_view_lists_safe_ticket_fields_and_empty_state(
    tmp_path: Path,
) -> None:
    with _client(tmp_path) as client:
        html = client.get("/").text
    script = _asset("app.js")

    for marker in (
        'id="my-tickets"',
        'id="my-tickets-panel"',
        'id="my-tickets-list"',
        "My tickets",
        'id="close-tickets"',
    ):
        assert marker in html, marker
    assert 'fetch("/api/tickets"' in script
    assert "loadTickets" in script
    assert "renderTickets" in script
    assert "staff_reply" in script
    assert "No tickets yet." in script
    assert "No staff reply yet." in script
    assert "ticket.summary" in script
    assert "ticket.status" in script
    assert "ticket.ticket_id" in script


def test_W6_talk_to_a_person_requests_asked_for_human_handover() -> None:
    html = _page("index.html")
    script = _asset("app.js")

    assert 'id="talk-to-person"' in html
    assert "Talk to a person" in html
    assert 'data-reason="asked_for_human"' in html
    assert "asked_for_human" in script
    assert "talkToPerson" in script
    assert "talk to a person" in script.lower()
    assert "sendMessage" in script


def test_W7_new_chat_resets_thread_and_logout_forgets_session() -> None:
    html = _page("index.html")
    script = _asset("app.js")

    assert 'id="new-chat"' in html
    assert "New chat" in html
    assert "Log out" in html
    assert 'id="customer-logout"' in html
    assert 'fetch("/api/logout"' in script
    assert "logoutCustomer" in script
    assert 'state.token = ""' in script
    assert "state.threadId" in script
    assert "crypto.randomUUID()" in script
    assert "replaceChildren" in script
    assert "localStorage" not in script
    assert "sessionStorage" not in script
    assert "state.customerName" in script


def test_W8_assets_have_no_secrets_external_urls_and_are_phone_friendly(
    tmp_path: Path,
) -> None:
    with _client(tmp_path) as client:
        page = client.get("/")
        styles = client.get("/static/styles.css")
        script = client.get("/static/app.js")

    assert page.status_code == 200
    assert styles.status_code == 200
    assert script.status_code == 200
    combined = "\n".join(
        [
            page.text,
            script.text,
            styles.text,
            _asset("login.js"),
            _asset("staff.js"),
        ]
    )

    for forbidden in (
        "GOOGLE_API_KEY",
        "GROQ_API_KEY",
        "LANGSMITH",
        "API_KEY",
        "Authorization",
        "Bearer ",
        "sk-",
        "AIza",
        "SESSION_SECRET",
        "STAFF_ACCOUNTS",
        "http://",
        "https://",
        "innerHTML",
        "outerHTML",
        "insertAdjacentHTML",
        "document.write",
        "eval(",
        "new Function",
    ):
        assert forbidden not in combined, forbidden

    for script_name in ("app.js", "login.js", "staff.js"):
        asset = _asset(script_name)
        calls = re.findall(r"""fetch\(\s*(["'])(.*?)\1""", asset)
        assert calls, script_name
        assert all(path.startswith("/") for _, path in calls), script_name

    assert "localStorage" not in script.text
    assert "sessionStorage" not in script.text
    assert "token" not in page.text.lower()
    assert "@media (max-width: 760px)" in styles.text
    assert ":focus-visible" in styles.text
    assert ".login-panel" in styles.text
    assert ".typing-note" in styles.text
    assert ".message-sources" in styles.text
    assert ".ticket-card" in styles.text
    for label in (
        'for="customer-id-input"',
        'for="last4-input"',
        'for="message-input"',
    ):
        assert label in page.text, label
