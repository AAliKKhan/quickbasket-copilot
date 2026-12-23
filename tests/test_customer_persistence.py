"""Tests for durable customer sessions, conversation history, and restore."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from psycopg import connect

from copilot import api as api_module
from copilot import customer_state as state_module
from copilot.customer_agent import load_customers
from copilot.customer_state import (
    InMemoryCustomerStateStore,
    PostgresCustomerStateStore,
    configured_database_url,
    hash_session_token,
)
from copilot.store import Store
from copilot.tickets import TicketDesk
from tests.fakes import ScriptedChatModel

TODAY = "2026-12-21"
ORIGIN = "http://localhost:3000"
ROOT = Path(__file__).resolve().parents[1]
FRONTEND_APP = ROOT / "frontend" / "app.js"


class FakeSearch:
    def __init__(self) -> None:
        self.result = {
            "found": True,
            "results": [
                {
                    "text": "Refunds are paid within 7 days.",
                    "source": "Refund policy - QuickBasket",
                    "file": "07-refund-policy.md",
                    "score": 0.94,
                }
            ],
            "error": None,
        }

    def search(self, query: str) -> dict[str, Any]:
        return self.result


def tool_call(name: str, args: dict[str, Any], call_id: str = "call_1") -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id}],
    )


@contextmanager
def _client(
    tmp_path: Path,
    model: ScriptedChatModel,
    *,
    state: InMemoryCustomerStateStore,
    max_messages: int = 20,
    store: Store | None = None,
    desk: TicketDesk | None = None,
) -> Iterator[TestClient]:
    app = api_module.create_app(
        model=model,
        store=store if store is not None else Store(today=TODAY),
        desk=desk if desk is not None else TicketDesk(":memory:"),
        search=FakeSearch(),
        customers=load_customers(),
        log_path=tmp_path / "logs" / "copilot.jsonl",
        frontend_origin=ORIGIN,
        max_messages=max_messages,
        customer_state=state,
    )
    with TestClient(app) as client:
        yield client


def _login(client: TestClient, customer_id: str = "C-101", last4: str = "4567") -> str:
    response = client.post(
        "/api/login", json={"customer_id": customer_id, "last4": last4}
    )
    assert response.status_code == 200
    token = response.json()["token"]
    assert isinstance(token, str) and token
    return token


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _chat(
    client: TestClient,
    token: str,
    message: str,
    chat_id: str = "chat-1",
) -> Any:
    return client.post(
        "/api/chat",
        headers=_headers(token),
        json={"chat_id": chat_id, "message": message},
    )


def _stream_chat(
    client: TestClient,
    token: str,
    message: str,
    chat_id: str = "chat-1",
) -> Any:
    return client.post(
        "/api/chat/stream",
        headers=_headers(token),
        json={"chat_id": chat_id, "message": message},
    )


def _done_event(response_text: str) -> dict[str, Any]:
    for line in response_text.splitlines():
        if not line.startswith("data: "):
            continue
        payload = json.loads(line[6:])
        if isinstance(payload, dict) and "reply" in payload and "chat_id" in payload:
            return payload
    raise AssertionError(f"No done event in stream response: {response_text!r}")


def _history(client: TestClient, token: str, query: str = "") -> dict[str, Any]:
    response = client.get(
        f"/api/conversations/latest{query}",
        headers=_headers(token),
    )
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, dict)
    return body


def test_shared_sessions_survive_instance_change(tmp_path: Path) -> None:
    shared = InMemoryCustomerStateStore(max_messages=20)
    model_a = ScriptedChatModel(script=["First reply."])
    model_b = ScriptedChatModel(script=["Second reply."])

    with _client(tmp_path, model_a, state=shared) as client_a, _client(
        tmp_path, model_b, state=shared
    ) as client_b:
        token = _login(client_a)
        first = _chat(client_a, token, "First question", "chat-shared")
        assert first.status_code == 200
        assert first.json()["reply"] == "First reply."

        second = _chat(client_b, token, "Second question", "chat-shared")
        assert second.status_code == 200
        assert second.json()["reply"] == "Second reply."

        context_text = "\n".join(str(message.content) for message in model_b.calls[0])
        assert "First question" in context_text
        assert "First reply." in context_text

        history = _history(client_b, token)
        assert history["chat_id"] == "chat-shared"
        assert [message["text"] for message in history["messages"]] == [
            "First question",
            "First reply.",
            "Second question",
            "Second reply.",
        ]


def test_logout_revokes_token_across_instances(tmp_path: Path) -> None:
    shared = InMemoryCustomerStateStore(max_messages=20)
    with _client(tmp_path, ScriptedChatModel(script=["Hello."]), state=shared) as client_a, _client(
        tmp_path, ScriptedChatModel(script=["Should not run."]), state=shared
    ) as client_b:
        token = _login(client_a)
        assert _chat(client_a, token, "Hello").status_code == 200

        assert client_b.post("/api/logout", headers=_headers(token)).status_code == 200

        assert client_a.get("/api/tickets", headers=_headers(token)).status_code == 401
        assert client_b.post(
            "/api/chat",
            headers=_headers(token),
            json={"chat_id": "chat-shared", "message": "After logout"},
        ).status_code == 401

        fresh_token = _login(client_b)
        history = _history(client_b, fresh_token)
        assert history["chat_id"] == "chat-1"
        assert [message["text"] for message in history["messages"]] == [
            "Hello",
            "Hello.",
        ]


def test_login_lock_and_message_limit_are_shared(tmp_path: Path) -> None:
    shared = InMemoryCustomerStateStore(max_messages=2, max_login_failures=5)
    with _client(tmp_path, ScriptedChatModel(script=[]), state=shared) as client_a, _client(
        tmp_path, ScriptedChatModel(script=[]), state=shared
    ) as client_b:
        for attempt in range(5):
            target = client_a if attempt % 2 == 0 else client_b
            wrong = target.post(
                "/api/login",
                json={"customer_id": "C-101", "last4": "0000"},
            )
            assert wrong.status_code == 401

        locked = client_b.post(
            "/api/login",
            json={"customer_id": "C-101", "last4": "4567"},
        )
        assert locked.status_code == 429
        assert locked.json()["detail"] == api_module.LOGIN_LOCKED_DETAIL

    limited_state = InMemoryCustomerStateStore(max_messages=2)
    model = ScriptedChatModel(script=["Reply one.", "Reply two."])
    with _client(tmp_path, model, state=limited_state) as client_a, _client(
        tmp_path, ScriptedChatModel(script=[]), state=limited_state
    ) as client_b:
        token = _login(client_a)
        assert _chat(client_a, token, "One").status_code == 200
        assert _chat(client_b, token, "Two").status_code == 200
        limited = _chat(client_a, token, "Three")
        assert limited.status_code == 429
        assert limited.json()["detail"] == api_module.CHAT_LIMITED_DETAIL


def test_session_tokens_are_hashed_and_expire(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del tmp_path
    now = [1_000.0]
    monkeypatch.setattr(state_module.time, "time", lambda: now[0])
    store = InMemoryCustomerStateStore(max_messages=20)

    token = store.issue("C-101", ttl_seconds=60)
    assert token != hash_session_token(token)
    assert store.customer_for(token) == "C-101"

    stored = repr(store.__dict__)
    assert token not in stored
    assert hash_session_token(token) in stored

    now[0] = 1_061.0
    assert store.customer_for(token) is None


def test_normal_and_streaming_chats_save_exchange(tmp_path: Path) -> None:
    shared = InMemoryCustomerStateStore(max_messages=20)
    reply = (
        "According to Refund policy - QuickBasket, refunds take up to "
        "seven working days for your order."
    )
    model = ScriptedChatModel(
        script=[
            tool_call("search_help", {"query": "refund time"}),
            reply,
            "Streaming reply.",
        ]
    )
    with _client(tmp_path, model, state=shared) as client:
        token = _login(client)
        normal = _chat(client, token, "How long do refunds take?", "chat-1")
        assert normal.status_code == 200
        assert normal.json()["sources"]

        streamed = _stream_chat(client, token, "Say that again", "chat-1")
        assert streamed.status_code == 200
        done = _done_event(streamed.text)
        assert done["chat_id"] == "chat-1"
        assert done["reply"] == "Streaming reply."

        history = _history(client, token)
        assert history["chat_id"] == "chat-1"
        messages = history["messages"]
        assert [message["role"] for message in messages] == [
            "user",
            "assistant",
            "user",
            "assistant",
        ]
        assert messages[0]["text"] == "How long do refunds take?"
        assert messages[1]["text"] == reply
        assert messages[1]["sources"] == ["Refund policy - QuickBasket"]
        assert messages[2]["text"] == "Say that again"
        assert messages[3]["text"] == "Streaming reply."


def test_latest_history_is_ordered_and_customer_scoped(tmp_path: Path) -> None:
    shared = InMemoryCustomerStateStore(max_messages=20)
    model = ScriptedChatModel(
        script=[
            "Old reply.",
            "New reply.",
            "Other customer reply.",
        ]
    )
    with _client(tmp_path, model, state=shared) as client:
        token_101 = _login(client, "C-101", "4567")
        assert _chat(client, token_101, "Old question", "chat-old").status_code == 200
        assert _chat(client, token_101, "New question", "chat-new").status_code == 200

        token_102 = _login(client, "C-102", "5678")
        assert _chat(
            client, token_102, "Other question", "chat-other"
        ).status_code == 200

        history_101 = _history(client, token_101)
        assert history_101["chat_id"] == "chat-new"
        assert [message["text"] for message in history_101["messages"]] == [
            "New question",
            "New reply.",
        ]

        history_102 = _history(client, token_102, "?customer_id=C-101")
        assert history_102["chat_id"] == "chat-other"
        assert [message["text"] for message in history_102["messages"]] == [
            "Other question",
            "Other customer reply.",
        ]
        assert "New question" not in json.dumps(history_102)

        oldest = shared.latest_conversation("C-101")
        assert oldest["chat_id"] == "chat-new"


def test_latest_history_is_empty_for_new_customer(tmp_path: Path) -> None:
    shared = InMemoryCustomerStateStore(max_messages=20)
    with _client(tmp_path, ScriptedChatModel(script=[]), state=shared) as client_a, _client(
        tmp_path, ScriptedChatModel(script=[]), state=shared
    ) as client_b:
        token = _login(client_a, "C-102", "5678")
        assert _history(client_a, token) == {"chat_id": None, "messages": []}
        assert _history(client_b, token) == {"chat_id": None, "messages": []}


def test_history_write_failure_does_not_break_chat(tmp_path: Path) -> None:
    class FailingHistoryStore(InMemoryCustomerStateStore):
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
            del customer_id, chat_id, message, reply, sources, ticket
            raise RuntimeError("history storage unavailable")

    shared = FailingHistoryStore(max_messages=20)
    log_path = tmp_path / "logs" / "copilot.jsonl"
    with _client(tmp_path, ScriptedChatModel(script=["Still works."]), state=shared) as client:
        token = _login(client)
        response = _chat(client, token, "Please answer")
        assert response.status_code == 200
        assert response.json()["reply"] == "Still works."
    logs = log_path.read_text(encoding="utf-8")
    assert "history" in logs
    assert "history storage unavailable" in logs


def test_frontend_restores_latest_history_safely(tmp_path: Path) -> None:
    del tmp_path
    script = FRONTEND_APP.read_text(encoding="utf-8")

    assert 'fetch("/api/conversations/latest"' in script
    assert "restoreLatestConversation" in script
    assert "await restoreLatestConversation()" in script
    assert "data.chat_id" in script
    assert "appendMessage(" in script
    assert "appendSources" in script
    assert "appendTicket" in script
    assert "state.threadId = data.chat_id" in script
    assert "replaceChildren" in script
    for forbidden in (
        "localStorage",
        "sessionStorage",
        "innerHTML",
        "outerHTML",
        "insertAdjacentHTML",
        "document.write",
        "eval(",
        "new Function",
    ):
        assert forbidden not in script


def test_database_url_and_in_memory_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert configured_database_url({}) is None
    assert configured_database_url({"DATABASE_URL": "   "}) is None
    assert (
        configured_database_url({"DATABASE_URL": "postgres://user:pass@example/db"})
        == "postgresql://user:pass@example/db"
    )
    assert (
        configured_database_url({"DATABASE_URL": "postgresql://user:pass@example/db"})
        == "postgresql://user:pass@example/db"
    )

    monkeypatch.setenv("DATABASE_URL", "postgresql://invalid.invalid/never-used")
    shared = InMemoryCustomerStateStore(max_messages=20)
    with _client(tmp_path, ScriptedChatModel(script=["Offline works."]), state=shared) as client:
        token = _login(client)
        response = _chat(client, token, "Hello")
        assert response.status_code == 200
        assert response.json()["reply"] == "Offline works."


@pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured.",
)
def test_postgres_state_store_round_trip() -> None:
    url = os.environ["TEST_DATABASE_URL"]
    store = PostgresCustomerStateStore(url, max_messages=20)
    customer_id = "C-TEST-POSTGRES"
    try:
        store.clear_failures(customer_id)
        token = store.issue(customer_id, ttl_seconds=60)
        assert store.customer_for(token) == customer_id

        with connect(url) as connection:
            row = connection.execute(
                "SELECT token_hash FROM customer_sessions WHERE customer_id = %s",
                (customer_id,),
            ).fetchone()
        assert row is not None
        assert row[0] == hash_session_token(token)
        assert token not in row[0]

        store.append_exchange(
            customer_id,
            "chat-postgres",
            "Hello database",
            "Stored reply.",
            sources=[{"source": "Policy", "score": 0.9}],
            ticket={"ticket_id": "T-0001", "status": "open"},
        )
        history = store.latest_conversation(customer_id)
        assert history["chat_id"] == "chat-postgres"
        assert [message["text"] for message in history["messages"]] == [
            "Hello database",
            "Stored reply.",
        ]
        assert history["messages"][1]["sources"][0]["source"] == "Policy"
        assert history["messages"][1]["ticket"]["ticket_id"] == "T-0001"

        store.revoke(token)
        assert store.customer_for(token) is None
        assert store.checkpointer() is not None
    finally:
        with connect(url, autocommit=True) as connection:
            for table in (
                "customer_messages",
                "customer_conversations",
                "customer_sessions",
                "customer_login_failures",
                "customer_message_events",
            ):
                connection.execute(
                    f"DELETE FROM {table} WHERE customer_id = %s",
                    (customer_id,),
                )
        store.close()
