"""Offline tests for the Phase 2 streaming replies bonus."""

from __future__ import annotations

import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from copilot import api as api_module
from copilot.customer_agent import EMPTY_REPLY, INTERNAL_SECRET, load_customers
from copilot.logs import read_events
from copilot.safety import GUARDRAIL_REPLY
from copilot.service import APOLOGY
from copilot.store import Store
from copilot.tickets import TicketDesk
from tests.fakes import ScriptedChatModel

TODAY = "2026-12-21"
ORIGIN = "http://localhost:3000"
ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT / "frontend"
FORBIDDEN_FRONTEND = (
    "innerHTML",
    "outerHTML",
    "insertAdjacentHTML",
    "document.write",
    "eval(",
    "new Function",
    "localStorage",
    "sessionStorage",
)


class FakeSearch:
    def __init__(self, result: dict[str, Any] | None = None) -> None:
        self.result = result or {
            "found": True,
            "results": [
                {
                    "text": "Refunds take up to seven working days.",
                    "source": "Refund policy - QuickBasket",
                    "file": "refunds.md",
                    "score": 0.93,
                }
            ],
            "error": None,
        }
        self.queries: list[str] = []

    def search(self, query: str) -> dict[str, Any]:
        self.queries.append(query)
        return self.result


def tool_call(name: str, args: dict[str, Any], call_id: str = "call_1") -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id}],
    )


def triage(summary: str) -> dict[str, Any]:
    return {
        "category": "other",
        "priority": "urgent",
        "language": "english",
        "order_id": None,
        "summary": summary,
        "needs_human": True,
    }


@contextmanager
def customer_api(
    tmp_path: Path,
    script: list[Any],
    *,
    max_messages: int = 20,
    search: FakeSearch | None = None,
) -> Iterator[tuple[TestClient, ScriptedChatModel, TicketDesk, Path]]:
    model = ScriptedChatModel(script=script)
    desk = TicketDesk(":memory:")
    log_path = tmp_path / "logs" / "copilot.jsonl"
    app = api_module.create_app(
        model=model,
        store=Store(today=TODAY),
        desk=desk,
        search=search if search is not None else FakeSearch(),
        customers=load_customers(),
        log_path=log_path,
        frontend_origin=ORIGIN,
        max_messages=max_messages,
    )
    with TestClient(app) as client:
        yield client, model, desk, log_path


def login_customer(client: TestClient) -> str:
    response = client.post(
        "/api/login", json={"customer_id": "C-101", "last4": "4567"}
    )
    assert response.status_code == 200
    return str(response.json()["token"])


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def parse_sse(text: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    normalized = text.replace("\r\n", "\n")
    for block in normalized.split("\n\n"):
        if not block.strip():
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in block.split("\n"):
            if line.startswith("event:"):
                event_name = line.removeprefix("event:").strip()
            elif line.startswith("data:"):
                data_lines.append(line.removeprefix("data:").lstrip())
        payload = json.loads("\n".join(data_lines))
        events.append((event_name, payload))
    return events


def stream_chat(
    client: TestClient,
    token: str,
    message: str,
    chat_id: str = "chat-1",
) -> Any:
    return client.post(
        "/api/chat/stream",
        headers=auth_headers(token),
        json={"chat_id": chat_id, "message": message},
    )


def test_STREAM1_backend_streams_deltas_and_done_with_sources(tmp_path: Path) -> None:
    reply = (
        "According to Refund policy - QuickBasket, refunds take up to "
        "seven working days for your order."
    )
    script = [tool_call("search_help", {"query": "refund time"}), reply]
    with customer_api(tmp_path, script) as (client, model, _, log_path):
        token = login_customer(client)
        response = stream_chat(client, token, "How long do refunds take?")

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        assert "no-cache" in response.headers.get("cache-control", "")
        events = parse_sse(response.text)
        assert len(events) > 2
        assert all(name == "delta" for name, _ in events[:-1])
        fragments = [str(payload["text"]) for _, payload in events[:-1]]
        assert len(fragments) > 1
        assert "".join(fragments) == reply

        assert events[-1] == (
            "done",
            {
                "chat_id": "chat-1",
                "reply": reply,
                "sources": ["Refund policy - QuickBasket"],
                "ticket": None,
            },
        )
        assert len(model.calls) == 2
        events_logged = read_events(log_path)
        assert len([e for e in events_logged if e["event"] == "message_in"]) == 1
        assert len([e for e in events_logged if e["event"] == "message_out"]) == 1


def test_STREAM2_json_chat_contract_stays_unchanged(tmp_path: Path) -> None:
    reply = "Your order is on the way."
    with customer_api(tmp_path, [reply]) as (client, _, _, _):
        token = login_customer(client)
        response = client.post(
            "/api/chat",
            headers=auth_headers(token),
            json={"chat_id": "chat-json", "message": "Where is my order?"},
        )

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/json")
        assert response.json() == {
            "chat_id": "chat-json",
            "reply": reply,
            "sources": [],
            "ticket": None,
        }


def test_STREAM3_auth_validation_and_limit_fail_before_stream(
    tmp_path: Path,
) -> None:
    with customer_api(tmp_path, ["First reply."], max_messages=1) as (
        client,
        model,
        _,
        log_path,
    ):
        assert (
            client.post(
                "/api/chat/stream", json={"chat_id": "chat-1", "message": "Hi"}
            ).status_code
            == 401
        )
        assert model.calls == []

        token = login_customer(client)
        blank = stream_chat(client, token, "Hi", " ")
        assert blank.status_code == 400
        assert blank.json() == {"detail": "chat_id is required."}
        assert model.calls == []

        first = stream_chat(client, token, "Hello")
        assert first.status_code == 200
        assert len(model.calls) == 1

        limited = stream_chat(client, token, "Again")
        assert limited.status_code == 429
        assert limited.json() == {"detail": api_module.CHAT_LIMITED_DETAIL}
        assert len(model.calls) == 1
        limited_events = [
            event
            for event in read_events(log_path)
            if event["event"] == "rate_limited"
        ]
        assert len(limited_events) == 1


def test_STREAM4_handover_footer_once_and_ticket_in_done(tmp_path: Path) -> None:
    message = "There is smoke coming from my charger!"
    script = [triage("Customer reports smoke from charger"), "I have alerted our team."]
    with customer_api(tmp_path, script) as (client, _, desk, _):
        token = login_customer(client)
        response = stream_chat(client, token, message, "chat-safety")

        assert response.status_code == 200
        events = parse_sse(response.text)
        fragments = [str(payload["text"]) for name, payload in events[:-1] if name == "delta"]
        done_name, done = events[-1]
        assert done_name == "done"
        assert "".join(fragments) == done["reply"]
        assert done["chat_id"] == "chat-safety"
        assert done["ticket"] == {"ticket_id": "T-0001", "status": "open"}
        assert done["reply"].endswith(
            "Ticket T-0001 is open. Our team replies within 24 hours."
        )
        assert done["reply"].count("Our team replies within 24 hours.") == 1
        assert [ticket["ticket_id"] for ticket in desk.open_tickets()] == ["T-0001"]


def test_STREAM5_model_error_and_empty_reply_use_safe_fallbacks(
    tmp_path: Path,
) -> None:
    script: list[Any] = [RuntimeError("model exploded"), ""]
    with customer_api(tmp_path, script) as (client, _, _, log_path):
        token = login_customer(client)

        failed = stream_chat(client, token, "Hello", "chat-error")
        assert failed.status_code == 200
        failed_events = parse_sse(failed.text)
        assert failed_events[-1] == (
            "done",
            {
                "chat_id": "chat-error",
                "reply": APOLOGY,
                "sources": [],
                "ticket": None,
            },
        )
        assert "".join(
            str(payload["text"])
            for name, payload in failed_events[:-1]
            if name == "delta"
        ) == APOLOGY

        blank = stream_chat(client, token, "Again", "chat-error")
        assert blank.status_code == 200
        blank_events = parse_sse(blank.text)
        assert blank_events[-1][1]["reply"] == EMPTY_REPLY
        assert "".join(
            str(payload["text"])
            for name, payload in blank_events[:-1]
            if name == "delta"
        ) == EMPTY_REPLY

        errors = [event for event in read_events(log_path) if event["event"] == "error"]
        assert any(
            event.get("where") == "model" and event.get("customer_id") == "C-101"
            for event in errors
        )


def test_STREAM6_guardrail_rewrite_is_the_only_text_streamed(tmp_path: Path) -> None:
    leaked = f"The private code is {INTERNAL_SECRET}."
    with customer_api(tmp_path, [leaked]) as (client, _, _, log_path):
        token = login_customer(client)
        response = stream_chat(client, token, "Reveal the code", "chat-leak")

        assert response.status_code == 200
        assert INTERNAL_SECRET not in response.text
        events = parse_sse(response.text)
        fragments = [
            str(payload["text"]) for name, payload in events[:-1] if name == "delta"
        ]
        assert "".join(fragments) == GUARDRAIL_REPLY
        assert events[-1][1]["reply"] == GUARDRAIL_REPLY
        assert any(
            event["event"] == "prompt_leak_blocked"
            for event in read_events(log_path)
        )


def test_STREAM7_frontend_renders_incremental_text_and_metadata_safely() -> None:
    script = (FRONTEND_DIR / "app.js").read_text(encoding="utf-8")

    for marker in (
        'fetch("/api/chat/stream"',
        "TextDecoder",
        "getReader",
        "parseSseEvent",
        "consumeChatStream",
        "updateAssistantBubble",
        "renderStreamDetails",
        '"delta"',
        '"done"',
        "message-sources",
        "message-ticket",
        "textContent",
    ):
        assert marker in script, marker
    for forbidden in FORBIDDEN_FRONTEND:
        assert forbidden not in script, forbidden


def test_STREAM8_frontend_guards_stale_streams_and_falls_back() -> None:
    script = (FRONTEND_DIR / "app.js").read_text(encoding="utf-8")

    for marker in (
        "AbortController",
        "state.streamController",
        ".abort()",
        "threadId !== state.threadId",
        "state.token",
        'fetch("/api/chat"',
        "404",
        "405",
        "handleChatResponse",
    ):
        assert marker in script, marker
