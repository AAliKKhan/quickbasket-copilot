"""Offline tests for chat resilience, clean UI and real streaming."""

from __future__ import annotations

import inspect
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from copilot import api as api_module
from copilot.customer_agent import load_customers
from copilot.customer_state import InMemoryCustomerStateStore
from copilot.store import Store
from copilot.tickets import TicketDesk
from tests.fakes import ScriptedChatModel

ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT / "frontend"
TEMPLATES_DIR = ROOT / "templates"
TODAY = "2026-12-21"
ORIGIN = "http://localhost:3000"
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


class FakeSearch:
    def search(self, query: str) -> dict[str, Any]:
        return {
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


def _app(tmp_path: Path):
    return api_module.create_app(
        model=ScriptedChatModel(script=["Refunds are paid within 7 days."]),
        store=Store(today=TODAY),
        desk=TicketDesk(":memory:"),
        search=FakeSearch(),
        customers=load_customers(),
        log_path=tmp_path / "logs" / "copilot.jsonl",
        frontend_origin=ORIGIN,
        max_messages=20,
        customer_state=InMemoryCustomerStateStore(),
    )


@contextmanager
def _client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(_app(tmp_path), base_url="https://testserver") as client:
        yield client


def _login(client: TestClient) -> str:
    response = client.post(
        "/api/login", json={"customer_id": "C-101", "last4": "4567"}
    )
    assert response.status_code == 200
    token = response.json()["token"]
    assert isinstance(token, str) and token
    return token


def _frontend(name: str) -> str:
    return (FRONTEND_DIR / name).read_text(encoding="utf-8")


def _html() -> str:
    return (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")


def test_CR1_login_sets_httponly_session_cookie(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/api/login", json={"customer_id": "C-101", "last4": "4567"}
        )

    assert response.status_code == 200
    cookie = response.headers.get("set-cookie", "").lower()
    assert "customer_session=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/" in cookie
    assert "secure" in cookie
    assert response.json()["customer_id"] == "C-101"


def test_CR2_cookie_auth_and_bearer_precedence(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        token = _login(client)

        cookie_only = client.get("/api/session")
        assert cookie_only.status_code == 200
        assert cookie_only.json()["customer_id"] == "C-101"

        good_bearer = client.get(
            "/api/session", headers={"Authorization": f"Bearer {token}"}
        )
        assert good_bearer.status_code == 200

        bad_bearer = client.get(
            "/api/session", headers={"Authorization": "Bearer not-a-session"}
        )
        assert bad_bearer.status_code == 401


def test_CR3_session_endpoint_restores_identity(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        assert client.get("/api/session").status_code == 401
        token = _login(client)
        restored = client.get(
            "/api/session", headers={"Authorization": f"Bearer {token}"}
        )

    assert restored.status_code == 200
    body = restored.json()
    assert body["customer_id"] == "C-101"
    assert isinstance(body["name"], str) and body["name"]


def test_CR4_logout_revokes_cookie_and_bearer_sessions(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        token = _login(client)
        cookie_value = client.cookies.get("customer_session")
        assert cookie_value

        logged_out = client.post("/api/logout")
        assert logged_out.status_code == 200
        cookie_header = logged_out.headers.get("set-cookie", "").lower()
        assert "customer_session=" in cookie_header
        assert "max-age=0" in cookie_header or "expires=" in cookie_header
        assert client.get("/api/session").status_code == 401
        assert (
            client.get(
                "/api/session",
                headers={"Cookie": f"customer_session={cookie_value}"},
            ).status_code
            == 401
        )

        bearer_client = TestClient(_app(tmp_path))
        with bearer_client:
            bearer_token = _login(bearer_client)
            response = bearer_client.post(
                "/api/logout",
                headers={"Authorization": f"Bearer {bearer_token}"},
            )
            assert response.status_code == 200
            assert (
                bearer_client.get(
                    "/api/session",
                    headers={"Authorization": f"Bearer {bearer_token}"},
                ).status_code
                == 401
            )


def test_CR5_frontend_restores_session_on_load_without_browser_storage() -> None:
    script = _frontend("app.js")

    for marker in (
        'fetch("/api/session"',
        "restoreSession",
        "void restoreSession();",
        "isSignedIn",
        'fetch("/api/conversations/latest"',
        "state.customerId",
        "state.customerName",
    ):
        assert marker in script, marker
    for forbidden in FORBIDDEN_FRONTEND:
        assert forbidden not in script, forbidden


def test_CR6_thread_id_is_hidden_from_customer_view() -> None:
    html = _html()
    match = re.search(r"<[^>]*id=\"thread-id\"[^>]*>", html)
    assert match is not None
    tag = match.group(0)
    assert "hidden" in tag
    assert 'aria-hidden="true"' in tag


def test_CR7_chat_ui_has_polish_and_quick_prompts() -> None:
    html = _html()
    script = _frontend("app.js")
    styles = _frontend("styles.css")

    for marker in (
        'class="chat-avatar"',
        'class="quick-prompts"',
        'data-prompt="',
        "Quick prompts",
        'id="chat-form"',
        'id="send-button"',
    ):
        assert marker in html, marker
    for marker in ("fillPrompt", "data-prompt", "messageInput", "focus()"):
        assert marker in script, marker
    for marker in (".chat-avatar", ".quick-prompts", ".quick-prompt", ".message-user"):
        assert marker in styles, marker


def test_CR8_async_stream_sends_keep_alive_and_paced_fragments(
    tmp_path: Path, monkeypatch
) -> None:
    api_source = (ROOT / "copilot" / "api.py").read_text(encoding="utf-8")
    assert inspect.isasyncgenfunction(api_module._stream_customer_chat)
    assert "asyncio.to_thread" in api_source
    assert "await asyncio.sleep(STREAM_CHUNK_DELAY_SECONDS)" in api_source
    assert ": keep-alive\\n\\n" in api_source

    def slow_chat(backend, customer_id, chat_id, message):
        time.sleep(0.04)
        return {
            "chat_id": chat_id,
            "reply": "Refunds are paid within 7 days.",
            "sources": [],
            "ticket": None,
        }

    monkeypatch.setattr(api_module, "STREAM_HEARTBEAT_SECONDS", 0.01)
    monkeypatch.setattr(api_module, "_execute_customer_chat", slow_chat)
    with _client(tmp_path) as client:
        _login(client)
        response = client.post(
            "/api/chat/stream",
            json={"chat_id": "chat-1", "message": "What is the refund policy?"},
        )

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    assert "no-cache" in response.headers["cache-control"]
    assert "no-transform" in response.headers["cache-control"]
    assert response.headers["x-accel-buffering"] == "no"
    assert ": keep-alive" in response.text
    deltas = re.findall(r'event: delta\ndata: \{"text": (".*?")\}\n\n', response.text)
    assert len(deltas) >= 3
    import json

    joined = "".join(json.loads(item) for item in deltas)
    assert joined == "Refunds are paid within 7 days."
    assert "keep-alive" not in joined


def test_CR9_safe_stream_contract_stays_intact() -> None:
    api_source = (ROOT / "copilot" / "api.py").read_text(encoding="utf-8")
    for marker in (
        "async def _stream_customer_chat",
        "_execute_customer_chat",
        '_sse_event("delta"',
        '_sse_event("done"',
        "text/event-stream",
        "STREAM_CHUNK_DELAY_SECONDS",
    ):
        assert marker in api_source, marker
    assert api_module.STREAM_CHUNK_CHARS <= 24
    assert 0.012 < api_module.STREAM_CHUNK_DELAY_SECONDS <= 0.03
