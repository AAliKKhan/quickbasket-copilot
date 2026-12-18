"""Static and served-page tests for the QuickBasket frontend bonus."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from copilot.api import create_app
from copilot.store import Store

FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"


def _asset(name: str) -> str:
    return (FRONTEND_DIR / name).read_text(encoding="utf-8")


def _client(tmp_path: Path) -> TestClient:
    app = create_app(
        store=Store(today="2026-12-21"),
        log_path=tmp_path / "copilot.jsonl",
    )
    return TestClient(app)


def test_FRONTEND1a_root_serves_page_and_static_assets_without_model(
    tmp_path: Path,
) -> None:
    with _client(tmp_path) as client:
        page = client.get("/")
        styles = client.get("/static/styles.css")
        script = client.get("/static/app.js")

    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    html = page.text
    for marker in (
        'id="chat-form"',
        'id="message-input"',
        'id="messages"',
        'id="thread-id"',
        'id="new-chat"',
        'id="chat-tab"',
        'id="staff-tab"',
        'id="staff-panel"',
        "/static/styles.css",
        "/static/app.js",
    ):
        assert marker in html, marker

    assert styles.status_code == 200
    assert "text/css" in styles.headers["content-type"]
    assert script.status_code == 200
    assert "javascript" in script.headers["content-type"]
    assert "fetch(" in script.text


def test_FRONTEND1b_chat_uses_thread_id_relative_post_and_error_states() -> None:
    script = _asset("app.js")
    assert "crypto.randomUUID()" in script
    assert "thread_id" in script
    assert 'fetch("/chat"' in script
    assert "pending_approval" in script
    assert "pending_refunds" in script
    assert "pending_refund" in script
    assert "try" in script and "catch" in script
    assert "error" in script.lower()
    assert "newChat" in script or "new-chat" in script
    assert "sending" in script


def test_FRONTEND1c_pending_notice_shows_refund_details() -> None:
    script = _asset("app.js")
    for marker in ("order_id", "sku", "reason", "amount", "thread_id"):
        assert marker in script, marker
    assert "textContent" in script
    assert "Approve" in script and "Reject" in script
    assert "New chat" in _asset("index.html")
    assert "thread-id" in _asset("index.html")


def test_FRONTEND2a_staff_panel_endpoints_approve_reject_and_polling() -> None:
    script = _asset("app.js")
    for endpoint in (
        'fetch("/chat"',
        'fetch("/approve"',
        'fetch("/tickets"',
        'fetch("/refunds"',
        'fetch("/logs/summary"',
    ):
        assert endpoint in script, endpoint
    for marker in ("decision", "approve", "reject", "reason", "setInterval", "3000"):
        assert marker in script, marker


def test_FRONTEND2b_page_has_staff_panel_sections_and_controls() -> None:
    html = _asset("index.html")
    for marker in (
        'id="pending-refunds"',
        'id="tickets-list"',
        'id="refunds-list"',
        'id="logs-summary"',
        'id="refresh-staff"',
        'id="staff-status"',
    ):
        assert marker in html, marker
    for heading in ("Waiting refunds", "Tickets", "Paid refunds", "Log summary"):
        assert heading in html, heading


def test_FRONTEND2c_empty_states_and_all_summary_labels_exist() -> None:
    script = _asset("app.js")
    for marker in (
        "No refunds waiting",
        "No tickets yet",
        "No refunds yet",
        "Messages in",
        "Messages out",
        "Tool calls",
        "Tool errors",
        "Blocked",
        "Refunds approved",
        "Refunds rejected",
        "Errors",
    ):
        assert marker in script or marker in _asset("index.html"), marker


def test_FRONTEND3a_no_secrets_external_urls_or_unsafe_html_sinks() -> None:
    html = _asset("index.html")
    script = _asset("app.js")
    styles = _asset("styles.css")
    combined = "\n".join((html, script, styles))

    for forbidden in (
        "GOOGLE_API_KEY",
        "GROQ_API_KEY",
        "LANGSMITH",
        "API_KEY",
        "Authorization",
        "Bearer ",
        "sk-",
        "AIza",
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

    calls = re.findall(r"""fetch\(\s*(["'])(.*?)\1""", script)
    assert calls
    assert all(path.startswith("/") for _, path in calls)


def test_FRONTEND3b_all_rendered_values_are_text_not_markup() -> None:
    script = _asset("app.js")
    assert script.count("textContent") >= 10
    assert "createElement" in script


def test_FRONTEND4a_accessibility_and_responsive_styles() -> None:
    html = _asset("index.html")
    styles = _asset("styles.css")
    assert 'lang="en"' in html
    assert 'name="viewport"' in html
    assert 'role="log"' in html
    assert 'aria-live="polite"' in html
    assert 'aria-selected="true"' in html
    assert '<label for="message-input"' in html
    assert "@media" in styles
    assert ":focus-visible" in styles
