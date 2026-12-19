"""Static and served-page tests for the QuickBasket frontend bonus."""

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


def test_FRONTEND1a_root_serves_public_chat_page_and_static_assets_without_model(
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
        "/static/styles.css",
        "/static/app.js",
    ):
        assert marker in html, marker
    for forbidden in (
        'id="chat-tab"',
        'id="staff-tab"',
        'id="staff-panel"',
        'id="pending-refunds"',
        'id="logout-button"',
        "/static/staff.js",
        "/static/login.js",
    ):
        assert forbidden not in html, forbidden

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


def test_FRONTEND1c_pending_notice_shows_refund_details_without_staff_actions() -> None:
    script = _asset("app.js")
    for marker in ("order_id", "sku", "reason", "amount", "thread_id"):
        assert marker in script, marker
    assert "textContent" in script
    assert '"Approve"' not in script and '"Reject"' not in script
    assert 'fetch("/approve"' not in script
    assert "Staff panel" not in script
    assert "New chat" in _page("index.html")
    assert "thread-id" in _page("index.html")


def test_FRONTEND2a_staff_script_posts_decisions_and_polls_relative_endpoints() -> None:
    staff_script = _asset("staff.js")
    for endpoint in (
        'fetch("/approve"',
        'fetch("/tickets"',
        'fetch("/refunds"',
        'fetch("/pending-refunds"',
        'fetch("/logs/summary"',
        'fetch("/auth/logout"',
    ):
        assert endpoint in staff_script, endpoint
    for marker in ("decision", "approve", "reject", "reason", "setInterval", "3000"):
        assert marker in staff_script, marker
    assert 'fetch("/chat"' not in staff_script
    assert 'fetch("/auth/login"' in _asset("login.js")


def test_FRONTEND2b_staff_page_has_panel_sections_and_controls_only() -> None:
    html = _page("staff.html")
    for marker in (
        'id="staff-panel"',
        'id="pending-refunds"',
        'id="tickets-list"',
        'id="refunds-list"',
        'id="logs-summary"',
        'id="refresh-staff"',
        'id="staff-status"',
        'id="staff-user"',
        'id="logout-button"',
        'id="chat-form"',
    ):
        if marker == 'id="chat-form"':
            assert marker not in html, marker
        else:
            assert marker in html, marker
    for heading in ("Waiting refunds", "Tickets", "Paid refunds", "Log summary"):
        assert heading in html, heading
    assert "Logout" in html


def test_FRONTEND2c_empty_states_and_all_summary_labels_exist() -> None:
    script = _asset("staff.js")
    all_staff_text = script + "\n" + _page("staff.html")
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
        assert marker in all_staff_text, marker


def test_FRONTEND3a_no_secrets_external_urls_or_unsafe_html_sinks() -> None:
    combined = "\n".join(
        _page(name) for name in ("index.html", "login.html", "staff.html")
    ) + "\n" + "\n".join(
        _asset(name) for name in ("app.js", "login.js", "staff.js", "styles.css")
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
        script = _asset(script_name)
        calls = re.findall(r"""fetch\(\s*(["'])(.*?)\1""", script)
        assert calls, script_name
        assert all(path.startswith("/") for _, path in calls), script_name


def test_FRONTEND3b_all_rendered_values_are_text_not_markup() -> None:
    scripts = "\n".join(_asset(name) for name in ("app.js", "staff.js"))
    assert scripts.count("textContent") >= 10
    assert "createElement" in scripts


def test_FRONTEND4a_accessibility_and_responsive_styles() -> None:
    index = _page("index.html")
    login = _page("login.html")
    staff = _page("staff.html")
    styles = _asset("styles.css")
    for page in (index, login, staff):
        assert 'lang="en"' in page
        assert 'name="viewport"' in page
    assert 'role="log"' in index
    assert 'aria-live="polite"' in index
    assert '<label for="message-input"' in index
    assert '<label for="username-input"' in login
    assert '<label for="password-input"' in login
    assert 'autocomplete="username"' in login
    assert 'autocomplete="current-password"' in login
    assert 'role="alert"' in login
    assert 'aria-live="polite"' in staff
    assert "@media" in styles
    assert ":focus-visible" in styles
