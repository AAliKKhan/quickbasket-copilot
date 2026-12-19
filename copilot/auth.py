"""Password hashing and signed session cookies for staff authentication."""

from __future__ import annotations

import base64
import getpass
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
from collections.abc import Mapping
from typing import Any

from dotenv import load_dotenv

PASSWORD_ALGORITHM = "pbkdf2_sha256"
PBKDF2_ITERATIONS = 600_000
SALT_BYTES = 16
HASH_BYTES = 32
MIN_SESSION_SECRET_LENGTH = 32
DEFAULT_SESSION_TTL_SECONDS = 8 * 60 * 60
_MAX_PBKDF2_ITERATIONS = 5_000_000


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode((value + padding).encode("ascii"))


def hash_password(
    password: str,
    *,
    iterations: int = PBKDF2_ITERATIONS,
    salt: bytes | None = None,
) -> str:
    """Return a salted PBKDF2 hash suitable for STAFF_ACCOUNTS."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must not be empty.")
    if not 1 <= iterations <= _MAX_PBKDF2_ITERATIONS:
        raise ValueError("PBKDF2 iterations are out of range.")
    salt_bytes = salt if salt is not None else secrets.token_bytes(SALT_BYTES)
    if not salt_bytes:
        raise ValueError("Salt must not be empty.")
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt_bytes,
        iterations,
        dklen=HASH_BYTES,
    )
    return "$".join(
        (
            PASSWORD_ALGORITHM,
            str(iterations),
            _b64encode(salt_bytes),
            _b64encode(digest),
        )
    )


def _parse_password_hash(encoded: str) -> tuple[int, bytes, bytes] | None:
    if not isinstance(encoded, str):
        return None
    parts = encoded.split("$")
    if len(parts) != 4 or parts[0] != PASSWORD_ALGORITHM:
        return None
    try:
        iterations = int(parts[1])
        salt = _b64decode(parts[2])
        digest = _b64decode(parts[3])
    except (ValueError, TypeError):
        return None
    if not 1 <= iterations <= _MAX_PBKDF2_ITERATIONS:
        return None
    if not salt or not digest:
        return None
    return iterations, salt, digest


def verify_password(password: str, encoded: str) -> bool:
    """Return True only when password matches a valid stored PBKDF2 hash."""
    if not isinstance(password, str) or not password:
        return False
    parsed = _parse_password_hash(encoded)
    if parsed is None:
        return False
    iterations, salt, expected = parsed
    actual = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
        dklen=len(expected),
    )
    return hmac.compare_digest(actual, expected)


class StaffAuth:
    """Admin-configured staff accounts and stateless signed sessions."""

    def __init__(
        self,
        accounts: Mapping[str, str] | None = None,
        session_secret: str | None = None,
    ) -> None:
        valid_accounts: dict[str, str] = {}
        for username, encoded in (accounts or {}).items():
            if (
                isinstance(username, str)
                and username.strip()
                and isinstance(encoded, str)
                and _parse_password_hash(encoded) is not None
            ):
                valid_accounts[username.strip()] = encoded
        secret = session_secret if isinstance(session_secret, str) else ""
        self._accounts = valid_accounts
        self._session_secret = secret

    @property
    def configured(self) -> bool:
        return bool(self._accounts) and len(self._session_secret) >= MIN_SESSION_SECRET_LENGTH

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> StaffAuth:
        if environ is None:
            load_dotenv()
            env: Mapping[str, str] = os.environ
        else:
            env = environ
        raw_accounts = env.get("STAFF_ACCOUNTS", "")
        accounts: Mapping[str, str] = {}
        if raw_accounts.strip():
            try:
                loaded: Any = json.loads(raw_accounts)
            except (TypeError, ValueError):
                loaded = {}
            if isinstance(loaded, dict):
                accounts = {
                    str(key): value
                    for key, value in loaded.items()
                    if isinstance(value, str)
                }
        return cls(
            accounts=accounts,
            session_secret=env.get("SESSION_SECRET", ""),
        )

    def verify_credentials(self, username: str, password: str) -> str | None:
        if not self.configured or not isinstance(username, str) or not isinstance(password, str):
            return None
        clean_username = username.strip()
        if not clean_username or not password:
            return None
        encoded = self._accounts.get(clean_username)
        if encoded is None:
            return None
        if not verify_password(password, encoded):
            return None
        return clean_username

    def _sign(self, payload: str) -> str:
        digest = hmac.new(
            self._session_secret.encode("utf-8"),
            payload.encode("ascii"),
            hashlib.sha256,
        ).digest()
        return _b64encode(digest)

    def issue_session(
        self,
        username: str,
        *,
        now: float | None = None,
        ttl_seconds: int = DEFAULT_SESSION_TTL_SECONDS,
    ) -> str:
        if not self.configured:
            raise RuntimeError("Staff authentication is not configured.")
        if not isinstance(username, str) or not username.strip():
            raise ValueError("Username must not be empty.")
        if ttl_seconds <= 0:
            raise ValueError("Session lifetime must be positive.")
        issued_at = int(time.time() if now is None else now)
        payload_data = {"sub": username.strip(), "exp": issued_at + ttl_seconds}
        payload = _b64encode(
            json.dumps(payload_data, separators=(",", ":"), sort_keys=True).encode("utf-8")
        )
        return f"{payload}.{self._sign(payload)}"

    def verify_session(self, token: str | None, *, now: float | None = None) -> str | None:
        if not self.configured or not isinstance(token, str) or not token:
            return None
        parts = token.split(".")
        if len(parts) != 2 or not parts[0] or not parts[1]:
            return None
        payload, signature = parts
        try:
            expected = self._sign(payload)
        except UnicodeEncodeError:
            return None
        if not hmac.compare_digest(signature, expected):
            return None
        try:
            data = json.loads(_b64decode(payload).decode("utf-8"))
        except (ValueError, TypeError, UnicodeDecodeError):
            return None
        if not isinstance(data, dict):
            return None
        username = data.get("sub")
        expires = data.get("exp")
        if not isinstance(username, str) or not username.strip():
            return None
        if not isinstance(expires, int) or isinstance(expires, bool):
            return None
        current = int(time.time() if now is None else now)
        if expires <= current:
            return None
        if username.strip() not in self._accounts:
            return None
        return username.strip()


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args != ["hash-password"]:
        print("Usage: python -m copilot.auth hash-password", file=sys.stderr)
        return 2
    password = getpass.getpass("Staff password: ")
    repeated = getpass.getpass("Repeat password: ")
    if not password:
        print("Password must not be empty.", file=sys.stderr)
        return 1
    if password != repeated:
        print("Passwords do not match.", file=sys.stderr)
        return 1
    print(hash_password(password))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
