"""Tests for staff authentication, page separation and protected staff APIs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from copilot.api import create_app
from copilot.auth import (
    MIN_SESSION_SECRET_LENGTH,
    StaffAuth,
    hash_password,
    verify_password,
)
from copilot.store import Store
from tests.fakes import ScriptedChatModel


def _auth() -> StaffAuth:
    return StaffAuth(
        accounts={"staff": hash_password("correct-horse-battery", iterations=1_000)},
        session_secret="test-session-secret-that-is-long-enough",
    )


def test_AUTH2a_staff_accounts_are_hashed_and_config_fails_closed() -> None:
    encoded = hash_password("correct-horse-battery", iterations=1_000)

    assert encoded.startswith("pbkdf2_sha256$")
    assert "correct-horse-battery" not in encoded
    assert verify_password("correct-horse-battery", encoded) is True
    assert verify_password("wrong-password", encoded) is False
    assert verify_password("correct-horse-battery", "not-a-valid-hash") is False

    auth = _auth()
    assert auth.configured is True
    assert auth.verify_credentials("staff", "correct-horse-battery") == "staff"
    assert auth.verify_credentials("staff", "wrong-password") is None
    assert auth.verify_credentials("unknown", "correct-horse-battery") is None
    assert auth.verify_credentials("", "correct-horse-battery") is None
    assert auth.verify_credentials("staff", "") is None

    assert StaffAuth.from_env({}).configured is False
    assert StaffAuth.from_env({"STAFF_ACCOUNTS": "not-json"}).configured is False
    short_secret = {
        "STAFF_ACCOUNTS": json.dumps({"staff": encoded}),
        "SESSION_SECRET": "x" * (MIN_SESSION_SECRET_LENGTH - 1),
    }
    assert StaffAuth.from_env(short_secret).configured is False
    bad_accounts = {
        "STAFF_ACCOUNTS": json.dumps({"staff": "plaintext-password"}),
        "SESSION_SECRET": "s" * MIN_SESSION_SECRET_LENGTH,
    }
    assert StaffAuth.from_env(bad_accounts).configured is False
    valid_env = {
        "STAFF_ACCOUNTS": json.dumps({"staff": encoded}),
        "SESSION_SECRET": "s" * MIN_SESSION_SECRET_LENGTH,
    }
    loaded = StaffAuth.from_env(valid_env)
    assert loaded.configured is True
    assert loaded.verify_credentials("staff", "correct-horse-battery") == "staff"


def test_AUTH2b_sessions_are_signed_expiring_and_tamper_evident() -> None:
    auth = _auth()

    token = auth.issue_session("staff", now=1_000, ttl_seconds=60)
    assert auth.verify_session(token, now=1_000) == "staff"
    assert auth.verify_session(token, now=1_059) == "staff"
    assert auth.verify_session(token, now=1_061) is None

    assert auth.verify_session("", now=1_000) is None
    assert auth.verify_session("not-a-token", now=1_000) is None
    assert auth.verify_session(token + "x", now=1_000) is None
    payload, signature = token.split(".")
    assert auth.verify_session(payload + "." + ("A" * len(signature)), now=1_000) is None
    assert auth.verify_session(payload + "." + signature[:-2] + "aa", now=1_000) is None

    other_auth = StaffAuth(
        accounts={"staff": hash_password("correct-horse-battery", iterations=1_000)},
        session_secret="another-session-secret-that-is-long-enough",
    )
    assert other_auth.verify_session(token, now=1_000) is None


def test_AUTH2c_unconfigured_auth_cannot_issue_or_verify_sessions() -> None:
    unconfigured = StaffAuth.from_env({})

    assert unconfigured.configured is False
    assert unconfigured.verify_credentials("staff", "anything") is None
    assert unconfigured.verify_session("anything") is None
    try:
        unconfigured.issue_session("staff")
    except RuntimeError:
        pass
    else:
        raise AssertionError("unconfigured auth must not issue a session")


def _client(
    tmp_path: Path,
    *,
    auth: StaffAuth | None = None,
    script: list[Any] | None = None,
    base_url: str = "http://testserver",
) -> TestClient:
    app = create_app(
        model=ScriptedChatModel(script=script or []),
        store=Store(today="2026-12-21"),
        log_path=tmp_path / "copilot.jsonl",
        staff_auth=_auth() if auth is None else auth,
    )
    return TestClient(app, base_url=base_url)


def _login(client: TestClient) -> None:
    response = client.post(
        "/auth/login",
        json={"username": "staff", "password": "correct-horse-battery"},
    )
    assert response.status_code == 200


def test_AUTH2b_login_sets_cookie_and_invalid_credentials_are_generic(
    tmp_path: Path,
) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/auth/login",
            json={"username": "staff", "password": "correct-horse-battery"},
        )
        assert response.status_code == 200
        assert response.json() == {"username": "staff"}
        cookie = response.headers["set-cookie"]
        assert "staff_session=" in cookie
        assert "HttpOnly" in cookie
        assert "SameSite=lax" in cookie or "samesite=lax" in cookie.lower()
        assert "Secure" not in cookie
        assert client.get("/auth/me").json() == {"username": "staff"}

        wrong = client.post(
            "/auth/login",
            json={"username": "staff", "password": "wrong-password"},
        )
        unknown = client.post(
            "/auth/login",
            json={"username": "unknown", "password": "correct-horse-battery"},
        )
        empty = client.post(
            "/auth/login",
            json={"username": "  ", "password": "correct-horse-battery"},
        )
        assert wrong.status_code == 401
        assert unknown.status_code == 401
        assert empty.status_code == 401
        assert wrong.json() == unknown.json() == empty.json()
        assert wrong.json()["detail"] == "Invalid username or password."

    with _client(tmp_path, base_url="https://testserver") as https_client:
        response = https_client.post(
            "/auth/login",
            json={"username": "staff", "password": "correct-horse-battery"},
        )
        assert response.status_code == 200
        assert "Secure" in response.headers["set-cookie"]

    with _client(tmp_path, auth=StaffAuth.from_env({})) as locked:
        response = locked.post(
            "/auth/login",
            json={"username": "staff", "password": "correct-horse-battery"},
        )
        assert response.status_code == 503
        assert response.json()["detail"] == "Staff login is not configured."
        assert locked.get("/auth/me").status_code == 401


def test_AUTH2c_logout_tampered_and_expired_sessions_are_rejected(
    tmp_path: Path,
) -> None:
    with _client(tmp_path) as client:
        _login(client)
        assert client.get("/auth/me").status_code == 200

        response = client.post("/auth/logout")
        assert response.status_code == 200
        assert response.json() == {"ok": True}
        assert "staff_session=" in response.headers["set-cookie"]
        assert "Max-Age=0" in response.headers["set-cookie"]
        assert client.get("/auth/me").status_code == 401
        assert client.get("/tickets").status_code == 401

        client.cookies.set("staff_session", "tampered-token")
        assert client.get("/auth/me").status_code == 401
        assert client.get("/refunds").status_code == 401

        expired = _auth().issue_session("staff", now=0, ttl_seconds=1)
        client.cookies.set("staff_session", expired)
        assert client.get("/auth/me").status_code == 401
        assert client.get("/logs/summary").status_code == 401


def test_AUTH3a_staff_apis_require_a_valid_session(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        approval = client.post(
            "/approve",
            json={"thread_id": "t-1", "decision": "approve", "reason": ""},
        )
        assert approval.status_code == 401
        assert client.get("/tickets").status_code == 401
        assert client.get("/refunds").status_code == 401
        assert client.get("/logs/summary").status_code == 401

    with _client(tmp_path, auth=StaffAuth.from_env({})) as locked:
        assert (
            locked.post(
                "/approve",
                json={"thread_id": "t-1", "decision": "approve", "reason": ""},
            ).status_code
            == 401
        )
        assert locked.get("/tickets").status_code == 401
        assert locked.get("/refunds").status_code == 401
        assert locked.get("/logs/summary").status_code == 401


def test_AUTH3b_staff_apis_work_after_login(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        _login(client)

        assert client.get("/tickets").json() == []
        assert client.get("/refunds").json() == []
        summary = client.get("/logs/summary")
        assert summary.status_code == 200
        assert summary.json()["messages_in"] == 0
        approval = client.post(
            "/approve",
            json={"thread_id": "t-1", "decision": "approve", "reason": ""},
        )
        assert approval.status_code == 409


def test_AUTH4d_pending_refunds_are_listed_only_to_staff(tmp_path: Path) -> None:
    args = {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}
    call = AIMessage(
        content="",
        tool_calls=[{"name": "issue_refund", "args": args, "id": "call_1"}],
    )
    script = [call, "Refund approved and paid."]
    with _client(tmp_path, script=script) as client:
        assert client.get("/pending-refunds").status_code == 401
        chat = client.post(
            "/chat",
            json={"thread_id": "chat-waiting", "message": "Please refund the damaged milk"},
        )
        assert chat.status_code == 200
        assert chat.json()["status"] == "pending_approval"

        _login(client)
        response = client.get("/pending-refunds")
        assert response.status_code == 200
        pending = response.json()
        assert len(pending) == 1
        assert pending[0]["thread_id"] == "chat-waiting"
        assert pending[0]["order_id"] == "QB-1001"
        assert pending[0]["sku"] == "F-102"
        assert pending[0]["reason"] == "damaged"
        assert pending[0]["amount"] == 520
        assert client.get("/refunds").json() == []

        approved = client.post(
            "/approve",
            json={"thread_id": "chat-waiting", "decision": "approve", "reason": ""},
        )
        assert approved.status_code == 200
        assert client.get("/pending-refunds").json() == []

    with _client(tmp_path, auth=StaffAuth.from_env({})) as locked:
        _login(locked)
        assert locked.get("/pending-refunds").status_code == 401


def test_AUTH3c_chat_stays_public_without_staff_session(tmp_path: Path) -> None:
    with _client(tmp_path, script=["Hello from the public chat."]) as client:
        response = client.post(
            "/chat",
            json={"thread_id": "public-thread", "message": "Hi there"},
        )

    assert response.status_code == 200
    assert response.json()["reply"] == "Hello from the public chat."


def test_AUTH1a_public_chat_page_has_no_staff_panel_or_tabs(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        page = client.get("/")

    assert page.status_code == 200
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
        "staff-panel",
        "chat-tab",
        "staff-tab",
        "Staff panel",
        "pending-refunds",
        "tickets-list",
        "refunds-list",
        "logs-summary",
        "refresh-staff",
        "/static/staff.js",
    ):
        assert forbidden not in html, forbidden


def test_AUTH1b_staff_page_redirects_without_session_and_shows_when_signed_in(
    tmp_path: Path,
) -> None:
    with _client(tmp_path) as client:
        response = client.get("/staff", follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/staff/login"

        login_page = client.get("/staff/login")
        assert login_page.status_code == 200
        for marker in (
            'id="login-form"',
            'id="username-input"',
            'id="password-input"',
            'id="login-status"',
            'id="sign-in-button"',
            "/static/login.js",
        ):
            assert marker in login_page.text, marker

        _login(client)
        staff_page = client.get("/staff", follow_redirects=False)
        assert staff_page.status_code == 200
        assert 'id="staff-panel"' in staff_page.text
        already_in = client.get("/staff/login", follow_redirects=False)
        assert already_in.status_code == 303
        assert already_in.headers["location"] == "/staff"

    with _client(tmp_path, auth=StaffAuth.from_env({})) as locked:
        response = locked.get("/staff", follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/staff/login"
        assert locked.get("/staff/login").status_code == 200


def test_AUTH1c_staff_html_is_not_served_as_public_static(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        for path in ("/static/staff.html", "/static/login.html", "/static/index.html"):
            assert client.get(path).status_code == 404
        assert client.get("/static/styles.css").status_code == 200
        assert client.get("/static/app.js").status_code == 200
        assert client.get("/static/login.js").status_code == 200
        assert client.get("/static/staff.js").status_code == 200


def test_AUTH4a_staff_page_contains_panel_only_and_logout(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        _login(client)
        page = client.get("/staff")

    assert page.status_code == 200
    html = page.text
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
        "Logout",
        "/static/staff.js",
    ):
        assert marker in html, marker
    for forbidden in (
        'id="chat-form"',
        'id="message-input"',
        'id="new-chat"',
        'id="messages"',
        "/static/app.js",
    ):
        assert forbidden not in html, forbidden


def test_AUTH4b_browser_assets_are_relative_safe_and_text_only() -> None:
    root = Path(__file__).resolve().parents[1]
    templates = root / "templates"
    frontend = root / "frontend"
    combined = "\n".join(
        (templates / name).read_text(encoding="utf-8")
        for name in ("index.html", "login.html", "staff.html")
    ) + "\n" + "\n".join(
        (frontend / name).read_text(encoding="utf-8")
        for name in ("app.js", "login.js", "staff.js", "styles.css")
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
        script = (frontend / script_name).read_text(encoding="utf-8")
        calls = re.findall(r"""fetch\(\s*(["'])(.*?)\1""", script)
        assert calls, script_name
        assert all(path.startswith("/") for _, path in calls), script_name
        assert "textContent" in script or script_name == "login.js"

    staff_script = (frontend / "staff.js").read_text(encoding="utf-8")
    assert 'fetch("/approve"' in staff_script
    assert 'fetch("/tickets"' in staff_script
    assert 'fetch("/refunds"' in staff_script
    assert 'fetch("/logs/summary"' in staff_script
    assert 'fetch("/auth/logout"' in staff_script
    assert "/staff/login" in staff_script
    assert "401" in staff_script
    assert "setInterval" in staff_script and "3000" in staff_script


def test_AUTH4c_login_script_validates_and_posts_to_auth_login() -> None:
    root = Path(__file__).resolve().parents[1]
    script = (root / "frontend" / "login.js").read_text(encoding="utf-8")
    html = (root / "templates" / "login.html").read_text(encoding="utf-8")

    for marker in (
        "preventDefault",
        ".trim()",
        'fetch("/auth/login"',
        "username",
        "password",
        "/staff",
        "catch",
        "error",
    ):
        assert marker in script, marker
    assert "crypto.randomUUID" not in script
    assert 'autocomplete="username"' in html
    assert 'autocomplete="current-password"' in html
    assert 'type="password"' in html
    assert 'role="alert"' in html
