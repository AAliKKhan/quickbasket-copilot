"""Shared durable state for customer sessions, rate limits and conversations."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import secrets
import threading
import time
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any, Protocol

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from copilot.auth import DEFAULT_SESSION_TTL_SECONDS

DEFAULT_MAX_MESSAGES = 20
DEFAULT_WINDOW_SECONDS = 600.0
DEFAULT_MAX_LOGIN_FAILURES = 5
_POOL_MAX_SIZE = 3
_POOL_OPEN_TIMEOUT_SECONDS = 10.0
_CHECKPOINTER_SETUP_LOCK_KEY = 524681124789

_SCHEMA_STATEMENTS: tuple[str, ...] = (
    "CREATE TABLE IF NOT EXISTS customer_sessions ("
    "token_hash TEXT PRIMARY KEY, "
    "customer_id TEXT NOT NULL, "
    "expires_at DOUBLE PRECISION NOT NULL)",
    "CREATE TABLE IF NOT EXISTS customer_login_failures ("
    "id BIGSERIAL PRIMARY KEY, "
    "customer_id TEXT NOT NULL, "
    "occurred_at DOUBLE PRECISION NOT NULL)",
    "CREATE INDEX IF NOT EXISTS customer_login_failures_customer_time "
    "ON customer_login_failures (customer_id, occurred_at)",
    "CREATE TABLE IF NOT EXISTS customer_message_events ("
    "id BIGSERIAL PRIMARY KEY, "
    "customer_id TEXT NOT NULL, "
    "occurred_at DOUBLE PRECISION NOT NULL)",
    "CREATE INDEX IF NOT EXISTS customer_message_events_customer_time "
    "ON customer_message_events (customer_id, occurred_at)",
    "CREATE TABLE IF NOT EXISTS customer_conversations ("
    "customer_id TEXT NOT NULL, "
    "chat_id TEXT NOT NULL, "
    "created_at TEXT NOT NULL, "
    "updated_at DOUBLE PRECISION NOT NULL, "
    "PRIMARY KEY (customer_id, chat_id))",
    "CREATE INDEX IF NOT EXISTS customer_conversations_customer_latest "
    "ON customer_conversations (customer_id, updated_at DESC)",
    "CREATE TABLE IF NOT EXISTS customer_messages ("
    "id BIGSERIAL PRIMARY KEY, "
    "customer_id TEXT NOT NULL, "
    "chat_id TEXT NOT NULL, "
    "role TEXT NOT NULL CHECK (role IN ('user', 'assistant')), "
    "text TEXT NOT NULL, "
    "sources JSONB NOT NULL DEFAULT '[]'::jsonb, "
    "ticket JSONB, "
    "created_at TEXT NOT NULL, "
    "FOREIGN KEY (customer_id, chat_id) "
    "REFERENCES customer_conversations (customer_id, chat_id) "
    "ON DELETE CASCADE)",
    "CREATE INDEX IF NOT EXISTS customer_messages_conversation_order "
    "ON customer_messages (customer_id, chat_id, id)",
)


class CustomerStateStore(Protocol):
    def issue(
        self, customer_id: str, *, ttl_seconds: int = DEFAULT_SESSION_TTL_SECONDS
    ) -> str: ...

    def customer_for(self, token: str | None) -> str | None: ...

    def revoke(self, token: str | None) -> None: ...

    def login_locked(self, customer_id: str) -> bool: ...

    def record_failure(self, customer_id: str) -> None: ...

    def clear_failures(self, customer_id: str) -> None: ...

    def allow_message(self, customer_id: str) -> bool: ...

    def append_exchange(
        self,
        customer_id: str,
        chat_id: str,
        message: str,
        reply: str,
        *,
        sources: list[Any],
        ticket: dict[str, Any] | None,
    ) -> None: ...

    def latest_conversation(self, customer_id: str) -> dict[str, Any]: ...

    def checkpointer(self) -> BaseCheckpointSaver: ...

    def close(self) -> None: ...


def configured_database_url(
    environ: Mapping[str, str] | None = None,
) -> str | None:
    """Return a normalized Postgres URL or None when persistence is not configured."""
    env = os.environ if environ is None else environ
    raw = env.get("DATABASE_URL", "").strip()
    if not raw:
        return None
    if raw.startswith("postgres://"):
        return "postgresql://" + raw[len("postgres://") :]
    return raw


def hash_session_token(token: str) -> str:
    """Hash a customer bearer token before it is stored or looked up."""
    if not isinstance(token, str):
        raise TypeError("Session token must be a string.")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _message_list(
    message: str,
    reply: str,
    sources: list[Any],
    ticket: dict[str, Any] | None,
    created_at: str,
) -> list[dict[str, Any]]:
    return [
        {
            "role": "user",
            "text": message,
            "sources": [],
            "ticket": None,
            "created_at": created_at,
        },
        {
            "role": "assistant",
            "text": reply,
            "sources": copy.deepcopy(list(sources or [])),
            "ticket": copy.deepcopy(ticket),
            "created_at": created_at,
        },
    ]


class InMemoryCustomerStateStore:
    """Process-local state used for tests and local runs without a database."""

    def __init__(
        self,
        max_messages: int = DEFAULT_MAX_MESSAGES,
        *,
        login_window_seconds: float = DEFAULT_WINDOW_SECONDS,
        message_window_seconds: float = DEFAULT_WINDOW_SECONDS,
        max_login_failures: int = DEFAULT_MAX_LOGIN_FAILURES,
        session_ttl_seconds: int = DEFAULT_SESSION_TTL_SECONDS,
        checkpointer: BaseCheckpointSaver | None = None,
    ) -> None:
        self._max_messages = max(0, int(max_messages))
        self._login_window_seconds = float(login_window_seconds)
        self._message_window_seconds = float(message_window_seconds)
        self._max_login_failures = max(0, int(max_login_failures))
        self._session_ttl_seconds = int(session_ttl_seconds)
        self._tokens: dict[str, tuple[str, float]] = {}
        self._failures: dict[str, list[float]] = {}
        self._messages: dict[str, list[float]] = {}
        self._conversations: dict[str, dict[str, dict[str, Any]]] = {}
        self._lock = threading.Lock()
        self._checkpointer = checkpointer if checkpointer is not None else InMemorySaver()

    def issue(
        self, customer_id: str, *, ttl_seconds: int = DEFAULT_SESSION_TTL_SECONDS
    ) -> str:
        if not isinstance(customer_id, str) or not customer_id.strip():
            raise ValueError("Customer ID must not be empty.")
        if ttl_seconds <= 0:
            raise ValueError("Session lifetime must be positive.")
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock:
            self._prune_sessions(now)
            self._tokens[hash_session_token(token)] = (
                customer_id.strip(),
                now + int(ttl_seconds),
            )
        return token

    def _prune_sessions(self, now: float) -> None:
        expired = [
            token_hash
            for token_hash, (_, expires_at) in self._tokens.items()
            if expires_at <= now
        ]
        for token_hash in expired:
            self._tokens.pop(token_hash, None)

    def customer_for(self, token: str | None) -> str | None:
        if not isinstance(token, str) or not token:
            return None
        now = time.time()
        token_hash = hash_session_token(token)
        with self._lock:
            record = self._tokens.get(token_hash)
            if record is None:
                return None
            customer_id, expires_at = record
            if expires_at <= now:
                self._tokens.pop(token_hash, None)
                return None
            return customer_id

    def revoke(self, token: str | None) -> None:
        if not isinstance(token, str) or not token:
            return
        with self._lock:
            self._tokens.pop(hash_session_token(token), None)

    def login_locked(self, customer_id: str) -> bool:
        now = time.monotonic()
        with self._lock:
            recent = [
                stamp
                for stamp in self._failures.get(customer_id, [])
                if now - stamp < self._login_window_seconds
            ]
            self._failures[customer_id] = recent
            return len(recent) >= self._max_login_failures

    def record_failure(self, customer_id: str) -> None:
        now = time.monotonic()
        with self._lock:
            recent = [
                stamp
                for stamp in self._failures.get(customer_id, [])
                if now - stamp < self._login_window_seconds
            ]
            recent.append(now)
            self._failures[customer_id] = recent

    def clear_failures(self, customer_id: str) -> None:
        with self._lock:
            self._failures.pop(customer_id, None)

    def allow_message(self, customer_id: str) -> bool:
        now = time.monotonic()
        with self._lock:
            recent = [
                stamp
                for stamp in self._messages.get(customer_id, [])
                if now - stamp < self._message_window_seconds
            ]
            if len(recent) >= self._max_messages:
                self._messages[customer_id] = recent
                return False
            recent.append(now)
            self._messages[customer_id] = recent
            return True

    def append_exchange(
        self,
        customer_id: str,
        chat_id: str,
        message: str,
        reply: str,
        *,
        sources: list[Any],
        ticket: dict[str, Any] | None,
    ) -> None:
        now = time.time()
        created_at = _now_iso()
        new_messages = _message_list(message, reply, sources, ticket, created_at)
        with self._lock:
            customer = self._conversations.setdefault(customer_id, {})
            conversation = customer.get(chat_id)
            if conversation is None:
                conversation = {
                    "created_at": created_at,
                    "updated_at": now,
                    "messages": [],
                }
                customer[chat_id] = conversation
            else:
                conversation["updated_at"] = now
            conversation["messages"].extend(new_messages)

    def latest_conversation(self, customer_id: str) -> dict[str, Any]:
        with self._lock:
            conversations = self._conversations.get(customer_id, {})
            if not conversations:
                return {"chat_id": None, "messages": []}
            chat_id, conversation = max(
                conversations.items(),
                key=lambda item: (
                    item[1]["updated_at"],
                    item[1]["created_at"],
                    item[0],
                ),
            )
            return {
                "chat_id": chat_id,
                "messages": copy.deepcopy(conversation["messages"]),
            }

    def checkpointer(self) -> BaseCheckpointSaver:
        return self._checkpointer

    def close(self) -> None:
        return None


class PostgresCustomerStateStore:
    """Shared durable customer state backed by Postgres."""

    def __init__(
        self,
        database_url: str,
        max_messages: int = DEFAULT_MAX_MESSAGES,
        *,
        login_window_seconds: float = DEFAULT_WINDOW_SECONDS,
        message_window_seconds: float = DEFAULT_WINDOW_SECONDS,
        max_login_failures: int = DEFAULT_MAX_LOGIN_FAILURES,
        session_ttl_seconds: int = DEFAULT_SESSION_TTL_SECONDS,
        pool: ConnectionPool | None = None,
    ) -> None:
        url = configured_database_url({"DATABASE_URL": database_url})
        if not url:
            raise ValueError("A Postgres DATABASE_URL is required.")
        self._max_messages = max(0, int(max_messages))
        self._login_window_seconds = float(login_window_seconds)
        self._message_window_seconds = float(message_window_seconds)
        self._max_login_failures = max(0, int(max_login_failures))
        self._session_ttl_seconds = int(session_ttl_seconds)
        self._owns_pool = pool is None
        if pool is None:
            pool = ConnectionPool(
                conninfo=url,
                min_size=0,
                max_size=_POOL_MAX_SIZE,
                kwargs={
                    "autocommit": True,
                    "prepare_threshold": 0,
                    "row_factory": dict_row,
                },
                open=False,
            )
            try:
                pool.open(wait=True, timeout=_POOL_OPEN_TIMEOUT_SECONDS)
            except Exception:
                pool.close()
                raise
        self._pool = pool
        self._checkpointer: PostgresSaver | None = None
        self._checkpointer_lock = threading.Lock()
        try:
            self._create_schema()
        except Exception:
            self.close()
            raise

    def _create_schema(self) -> None:
        with self._pool.connection() as connection:
            for statement in _SCHEMA_STATEMENTS:
                connection.execute(statement)

    def issue(
        self, customer_id: str, *, ttl_seconds: int = DEFAULT_SESSION_TTL_SECONDS
    ) -> str:
        if not isinstance(customer_id, str) or not customer_id.strip():
            raise ValueError("Customer ID must not be empty.")
        if ttl_seconds <= 0:
            raise ValueError("Session lifetime must be positive.")
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._pool.connection() as connection:
            connection.execute(
                "DELETE FROM customer_sessions WHERE expires_at <= %s", (now,)
            )
            connection.execute(
                "INSERT INTO customer_sessions "
                "(token_hash, customer_id, expires_at) VALUES (%s, %s, %s)",
                (hash_session_token(token), customer_id.strip(), now + int(ttl_seconds)),
            )
        return token

    def customer_for(self, token: str | None) -> str | None:
        if not isinstance(token, str) or not token:
            return None
        now = time.time()
        token_hash = hash_session_token(token)
        with self._pool.connection() as connection:
            row = connection.execute(
                "SELECT customer_id, expires_at FROM customer_sessions "
                "WHERE token_hash = %s",
                (token_hash,),
            ).fetchone()
            if row is None:
                return None
            if float(row["expires_at"]) <= now:
                connection.execute(
                    "DELETE FROM customer_sessions WHERE token_hash = %s",
                    (token_hash,),
                )
                return None
            return str(row["customer_id"])

    def revoke(self, token: str | None) -> None:
        if not isinstance(token, str) or not token:
            return
        with self._pool.connection() as connection:
            connection.execute(
                "DELETE FROM customer_sessions WHERE token_hash = %s",
                (hash_session_token(token),),
            )

    def login_locked(self, customer_id: str) -> bool:
        now = time.time()
        cutoff = now - self._login_window_seconds
        with self._pool.connection() as connection:
            with connection.transaction():
                connection.execute(
                    "DELETE FROM customer_login_failures "
                    "WHERE customer_id = %s AND occurred_at <= %s",
                    (customer_id, cutoff),
                )
                row = connection.execute(
                    "SELECT COUNT(*) AS count FROM customer_login_failures "
                    "WHERE customer_id = %s AND occurred_at > %s",
                    (customer_id, cutoff),
                ).fetchone()
                return int(row["count"] if row is not None else 0) >= self._max_login_failures

    def record_failure(self, customer_id: str) -> None:
        now = time.time()
        cutoff = now - self._login_window_seconds
        with self._pool.connection() as connection:
            with connection.transaction():
                connection.execute(
                    "DELETE FROM customer_login_failures "
                    "WHERE customer_id = %s AND occurred_at <= %s",
                    (customer_id, cutoff),
                )
                connection.execute(
                    "INSERT INTO customer_login_failures "
                    "(customer_id, occurred_at) VALUES (%s, %s)",
                    (customer_id, now),
                )

    def clear_failures(self, customer_id: str) -> None:
        with self._pool.connection() as connection:
            connection.execute(
                "DELETE FROM customer_login_failures WHERE customer_id = %s",
                (customer_id,),
            )

    def allow_message(self, customer_id: str) -> bool:
        now = time.time()
        cutoff = now - self._message_window_seconds
        with self._pool.connection() as connection:
            with connection.transaction():
                connection.execute(
                    "DELETE FROM customer_message_events "
                    "WHERE customer_id = %s AND occurred_at <= %s",
                    (customer_id, cutoff),
                )
                row = connection.execute(
                    "SELECT COUNT(*) AS count FROM customer_message_events "
                    "WHERE customer_id = %s AND occurred_at > %s",
                    (customer_id, cutoff),
                ).fetchone()
                count = int(row["count"] if row is not None else 0)
                if count >= self._max_messages:
                    return False
                connection.execute(
                    "INSERT INTO customer_message_events "
                    "(customer_id, occurred_at) VALUES (%s, %s)",
                    (customer_id, now),
                )
                return True

    def append_exchange(
        self,
        customer_id: str,
        chat_id: str,
        message: str,
        reply: str,
        *,
        sources: list[Any],
        ticket: dict[str, Any] | None,
    ) -> None:
        now = time.time()
        created_at = _now_iso()
        with self._pool.connection() as connection:
            with connection.transaction():
                connection.execute(
                    "INSERT INTO customer_conversations "
                    "(customer_id, chat_id, created_at, updated_at) "
                    "VALUES (%s, %s, %s, %s) "
                    "ON CONFLICT (customer_id, chat_id) "
                    "DO UPDATE SET updated_at = EXCLUDED.updated_at",
                    (customer_id, chat_id, created_at, now),
                )
                connection.execute(
                    "INSERT INTO customer_messages "
                    "(customer_id, chat_id, role, text, sources, ticket, created_at) "
                    "VALUES (%s, %s, 'user', %s, %s, %s, %s)",
                    (
                        customer_id,
                        chat_id,
                        message,
                        Jsonb([]),
                        None,
                        created_at,
                    ),
                )
                connection.execute(
                    "INSERT INTO customer_messages "
                    "(customer_id, chat_id, role, text, sources, ticket, created_at) "
                    "VALUES (%s, %s, 'assistant', %s, %s, %s, %s)",
                    (
                        customer_id,
                        chat_id,
                        reply,
                        Jsonb(list(sources or [])),
                        Jsonb(ticket) if ticket is not None else None,
                        created_at,
                    ),
                )

    def latest_conversation(self, customer_id: str) -> dict[str, Any]:
        with self._pool.connection() as connection:
            latest = connection.execute(
                "SELECT chat_id FROM customer_conversations "
                "WHERE customer_id = %s "
                "ORDER BY updated_at DESC, created_at DESC, chat_id DESC LIMIT 1",
                (customer_id,),
            ).fetchone()
            if latest is None:
                return {"chat_id": None, "messages": []}
            chat_id = str(latest["chat_id"])
            rows = connection.execute(
                "SELECT role, text, sources, ticket, created_at "
                "FROM customer_messages "
                "WHERE customer_id = %s AND chat_id = %s ORDER BY id",
                (customer_id, chat_id),
            ).fetchall()
        messages: list[dict[str, Any]] = []
        for row in rows:
            sources = row["sources"]
            if isinstance(sources, str):
                sources = json.loads(sources)
            ticket = row["ticket"]
            if isinstance(ticket, str):
                ticket = json.loads(ticket)
            messages.append(
                {
                    "role": str(row["role"]),
                    "text": str(row["text"]),
                    "sources": sources if isinstance(sources, list) else [],
                    "ticket": ticket if isinstance(ticket, dict) else None,
                    "created_at": str(row["created_at"]),
                }
            )
        return {"chat_id": chat_id, "messages": messages}

    def checkpointer(self) -> BaseCheckpointSaver:
        with self._checkpointer_lock:
            if self._checkpointer is None:
                saver = PostgresSaver(self._pool)
                with self._pool.connection() as connection:
                    connection.execute(
                        "SELECT pg_advisory_lock(%s)",
                        (_CHECKPOINTER_SETUP_LOCK_KEY,),
                    )
                    try:
                        saver.setup()
                    finally:
                        connection.execute(
                            "SELECT pg_advisory_unlock(%s)",
                            (_CHECKPOINTER_SETUP_LOCK_KEY,),
                        )
                self._checkpointer = saver
            return self._checkpointer

    def close(self) -> None:
        if self._owns_pool and not self._pool.closed:
            self._pool.close()
