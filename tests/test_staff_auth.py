"""Tests for staff authentication, page separation and protected staff APIs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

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


def test_AUTH3c_chat_stays_public_without_staff_session(tmp_path: Path) -> None:
    with _client(tmp_path, script=["Hello from the public chat."]) as client:
        response = client.post(
            "/chat",
            json={"thread_id": "public-thread", "message": "Hi there"},
        )

    assert response.status_code == 200
    assert response.json()["reply"] == "Hello from the public chat."
