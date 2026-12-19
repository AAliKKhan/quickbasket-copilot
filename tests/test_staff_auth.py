"""Tests for staff authentication, page separation and protected staff APIs."""

from __future__ import annotations

import json

from copilot.auth import (
    MIN_SESSION_SECRET_LENGTH,
    StaffAuth,
    hash_password,
    verify_password,
)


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
