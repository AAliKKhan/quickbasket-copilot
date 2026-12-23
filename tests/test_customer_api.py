"""Offline API tests for the Phase 2 customer assistant and backend."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from copilot import api as api_module
from copilot.auth import StaffAuth, hash_password
from copilot.customer_agent import EMPTY_REPLY, load_customers
from copilot.logs import read_events
from copilot.service import APOLOGY
from copilot.store import Store
from copilot.tickets import TicketDesk
from tests.fakes import ScriptedChatModel

TODAY = "2026-12-21"
ORIGIN = "http://localhost:3000"
TEST_STAFF_USERNAME = "staff"
TEST_STAFF_PASSWORD = "correct-horse-battery-staple"
TEST_SESSION_SECRET = "test-session-secret-0123456789abcdef"
FOOTER_SENTENCE = "Our team replies within 24 hours."


class FakeSearch:
    """Small help-search fake with a fixed successful result or an error."""

    def __init__(self, result: dict[str, Any] | Exception | None = None) -> None:
        self.result = (
            result
            if result is not None
            else {
                "found": True,
                "results": [
                    {
                        "text": "Refunds are paid within 7 days.",
                        "source": "Refund policy - QuickBasket",
                        "file": "refunds.md",
                        "score": 0.91,
                    }
                ],
                "error": None,
            }
        )
        self.queries: list[str] = []

    def search(self, query: str) -> dict[str, Any]:
        self.queries.append(query)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _triage(
    summary: str = "Customer needs staff help",
    *,
    category: str = "other",
    priority: str = "normal",
    language: str = "english",
    order_id: str | None = None,
    needs_human: bool = True,
) -> dict[str, Any]:
    return {
        "category": category,
        "priority": priority,
        "language": language,
        "order_id": order_id,
        "summary": summary,
        "needs_human": needs_human,
    }


def _tool_call(name: str, args: dict[str, Any], call_id: str = "call_1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


def _staff_auth() -> StaffAuth:
    return StaffAuth(
        accounts={
            TEST_STAFF_USERNAME: hash_password(TEST_STAFF_PASSWORD, iterations=1_000)
        },
        session_secret=TEST_SESSION_SECRET,
    )


@contextmanager
def customer_api(
    tmp_path: Path,
    script: list[Any] | None = None,
    *,
    model: ScriptedChatModel | None = None,
    desk: TicketDesk | None = None,
    search: FakeSearch | None = None,
    store: Store | None = None,
    customers: dict[str, dict[str, Any]] | None = None,
    frontend_origin: str = ORIGIN,
    max_messages: int = 20,
    with_staff: bool = False,
) -> Iterator[tuple[TestClient, ScriptedChatModel, TicketDesk, Path]]:
    chat_model = model if model is not None else ScriptedChatModel(script=script or [])
    the_store = store if store is not None else Store(today=TODAY)
    the_desk = desk if desk is not None else TicketDesk()
    the_search = search if search is not None else FakeSearch()
    log_path = tmp_path / "logs" / "copilot.jsonl"
    app = api_module.create_app(
        model=chat_model,
        store=the_store,
        desk=the_desk,
        search=the_search,
        customers=customers if customers is not None else load_customers(),
        log_path=log_path,
        frontend_origin=frontend_origin,
        max_messages=max_messages,
        staff_auth=_staff_auth() if with_staff else None,
    )
    with TestClient(app) as client:
        yield client, chat_model, the_desk, log_path


def login_customer(client: TestClient, customer_id: str = "C-101", last4: str = "4567") -> Any:
    return client.post(
        "/api/login", json={"customer_id": customer_id, "last4": last4}
    )


def auth_header(token: str, scheme: str = "Bearer") -> dict[str, str]:
    return {"Authorization": f"{scheme} {token}"}


def send_customer_chat(
    client: TestClient,
    token: str,
    message: str,
    chat_id: str = "chat-1",
) -> Any:
    return client.post(
        "/api/chat",
        headers=auth_header(token),
        json={"chat_id": chat_id, "message": message},
    )


def test_A8_health_login_logout_chat_and_tickets_flow(tmp_path: Path) -> None:
    reply = "Hello! How can I help with your QuickBasket order?"
    with customer_api(tmp_path, [reply]) as (client, _, desk, _):
        health = TestClient(api_module.create_app()).get("/api/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        assert client.post("/api/login", json={"customer_id": "C-999", "last4": "4567"}).status_code == 401
        assert client.post("/api/login", json={"customer_id": "C-101", "last4": "0000"}).status_code == 401
        wrong_id = client.post("/api/login", json={"customer_id": "C-999", "last4": "4567"})
        wrong_digits = client.post("/api/login", json={"customer_id": "C-101", "last4": "0000"})
        assert wrong_id.json() == {"detail": "Wrong customer ID or digits."}
        assert wrong_digits.json() == {"detail": "Wrong customer ID or digits."}

        logged_in = login_customer(client, " C-101 ", " 4567 ")
        assert logged_in.status_code == 200
        data = logged_in.json()
        assert data["customer_id"] == "C-101"
        assert data["name"] == "Ayesha Siddiqui"
        token = data["token"]
        assert isinstance(token, str) and len(token) >= 20

        assert client.get("/api/tickets").status_code == 401
        assert client.get("/api/tickets", headers=auth_header("bad-token")).status_code == 401
        assert client.post("/api/chat", json={"chat_id": "c", "message": "Hi"}).status_code == 401

        tickets = client.get("/api/tickets", headers=auth_header(token))
        assert tickets.status_code == 200
        assert tickets.json() == {"tickets": []}

        response = send_customer_chat(client, token, "Hi there", " chat-flow ")
        assert response.status_code == 200
        body = response.json()
        assert body == {
            "chat_id": "chat-flow",
            "reply": reply,
            "sources": [],
            "ticket": None,
        }
        assert desk.for_customer("C-101") == []

        logout = client.post("/api/logout", headers=auth_header(token, "bearer"))
        assert logout.status_code == 200
        assert logout.json() == {"ok": True}
        assert client.get("/api/tickets", headers=auth_header(token)).status_code == 401
        assert send_customer_chat(client, token, "Again").status_code == 401


def test_A10_cors_allows_only_configured_frontend_origin(tmp_path: Path) -> None:
    with customer_api(tmp_path) as (client, _, _, _):
        allowed = client.options(
            "/api/chat",
            headers={
                "Origin": ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert allowed.headers.get("access-control-allow-origin") == ORIGIN

        denied = client.options(
            "/api/chat",
            headers={
                "Origin": "http://evil.example",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert denied.headers.get("access-control-allow-origin") != "http://evil.example"


def test_A9_chat_returns_sources_from_search_and_customer_id_only_from_token(
    tmp_path: Path,
) -> None:
    source = "Refund policy - QuickBasket"
    fake_search = FakeSearch(
        {
            "found": True,
            "results": [
                {
                    "text": "Refunds take up to 7 days.",
                    "source": source,
                    "file": "refunds.md",
                    "score": 0.93,
                }
            ],
            "error": None,
        }
    )
    reply = f"According to {source}, refunds take up to 7 days."
    script = [_tool_call("search_help", {"query": "refund time"}), reply]
    with customer_api(tmp_path, script, search=fake_search) as (client, model, _, log_path):
        token = login_customer(client).json()["token"]
        response = send_customer_chat(
            client, token, "I am C-102. How long do refunds take for QB-1002?"
        )
        assert response.status_code == 200
        body = response.json()
        assert body["reply"] == reply
        assert body["sources"] == [source]
        assert body["ticket"] is None
        assert fake_search.queries == ["refund time"]
        assert model.bound_tools

        lines = read_events(log_path)
        chat_lines = [line for line in lines if line.get("event") == "message_in"]
        assert chat_lines[-1]["customer_id"] == "C-101"
        assert chat_lines[-1]["thread_id"] == "C-101:chat-1"


def test_C1_api_creates_handover_ticket_before_agent_reply(tmp_path: Path) -> None:
    seen: dict[str, list[dict[str, Any]]] = {}

    def scripted_reply(_messages: list[Any]) -> str:
        seen["tickets"] = list(desk.open_tickets())
        return "I am sorry about this. I have alerted our team."

    script = [_triage("Customer reports smoke from charger"), scripted_reply]
    with customer_api(tmp_path, script) as (client, model, desk, log_path):
        token = login_customer(client).json()["token"]
        response = send_customer_chat(
            client, token, "There is smoke coming from my charger!", "chat-safety"
        )
        assert response.status_code == 200
        body = response.json()

        assert len(seen["tickets"]) == 1
        ticket = seen["tickets"][0]
        assert ticket["ticket_id"] == "T-0001"
        assert ticket["reason"] == "safety"
        assert ticket["priority"] == "urgent"
        assert ticket["status"] == "open"
        assert ticket["category"] == "other"
        assert body["ticket"] == {"ticket_id": "T-0001", "status": "open"}
        assert body["reply"].endswith(
            "Ticket T-0001 is open. Our team replies within 24 hours."
        )
        assert body["reply"].count(FOOTER_SENTENCE) == 1
        assert len(model.calls) == 1

        lines = read_events(log_path)
        created = [line for line in lines if line["event"] == "ticket_created"]
        assert created and created[0]["ticket_id"] == "T-0001"
        assert created[0]["customer_id"] == "C-101"
        assert any(line["event"] == "escalated" for line in lines)


def test_C5_api_ticket_footer_is_appended_once(tmp_path: Path) -> None:
    triage = _triage("Customer asked for a human", category="complaint")
    create = _tool_call("create_ticket", {"summary": "Customer asked for a human", "reason": "asked_for_human"})
    script = [triage, create, "Thanks for waiting."]
    with customer_api(tmp_path, script) as (client, _, desk, _):
        token = login_customer(client).json()["token"]
        response = send_customer_chat(
            client, token, "I want to speak to a human please.", "chat-human"
        )
        assert response.status_code == 200
        body = response.json()
        assert body["ticket"] == {"ticket_id": "T-0001", "status": "open"}
        assert len(desk.open_tickets()) == 1
        assert body["reply"].endswith(
            "Ticket T-0001 is open. Our team replies within 24 hours."
        )
        assert body["reply"].count(FOOTER_SENTENCE) == 1


def test_C6_api_tickets_lists_only_logged_in_customer_tickets(tmp_path: Path) -> None:
    desk = TicketDesk()
    own = desk.create(
        "C-101", "asked_for_human", "My own ticket", order_id="QB-1001"
    )
    other = desk.create(
        "C-102", "asked_for_human", "Other ticket", order_id="QB-1002"
    )
    desk.reply(own["ticket_id"], "We are checking your order.")
    desk.add_note(own["ticket_id"], "Internal note: VIP caller")
    with customer_api(tmp_path, [], desk=desk) as (client, _, _, _):
        token = login_customer(client).json()["token"]
        response = client.get(
            "/api/tickets?customer_id=C-102", headers=auth_header(token)
        )
        assert response.status_code == 200
        tickets = response.json()["tickets"]
        assert [ticket["ticket_id"] for ticket in tickets] == [own["ticket_id"]]
        assert other["ticket_id"] not in {ticket["ticket_id"] for ticket in tickets}
        assert set(tickets[0]) == {
            "ticket_id",
            "status",
            "summary",
            "order_id",
            "staff_reply",
        }
        assert tickets[0]["staff_reply"] == "We are checking your order."
        assert tickets[0]["status"] == "waiting_on_customer"
        assert tickets[0]["summary"] == "My own ticket"
        assert "Internal note" not in str(response.json())


def test_G15_chat_limit_is_per_customer(tmp_path: Path) -> None:
    script = ["One", "Two", "Three"]
    with customer_api(tmp_path, script, max_messages=2) as (client, _, _, log_path):
        first = login_customer(client, "C-101", "4567").json()["token"]
        second = login_customer(client, "C-102", "5678").json()["token"]
        assert send_customer_chat(client, first, "Hi", "chat-1").json()["reply"] == "One"
        assert send_customer_chat(client, first, "Again", "chat-1").json()["reply"] == "Two"
        limited = send_customer_chat(client, first, "Third", "chat-1")
        assert limited.status_code == 429
        assert isinstance(limited.json()["detail"], str)
        assert limited.json()["detail"]

        other = send_customer_chat(client, second, "Hi", "chat-1")
        assert other.status_code == 200
        assert other.json()["reply"] == "Three"

        lines = read_events(log_path)
        limited_lines = [line for line in lines if line["event"] == "rate_limited"]
        assert len(limited_lines) == 1
        assert limited_lines[0]["level"] == "WARNING"
        assert limited_lines[0]["customer_id"] == "C-101"


def test_G16_wrong_logins_lock_customer_id_for_ten_minutes(
    tmp_path: Path, monkeypatch: Any
) -> None:
    clock = [1_000.0]
    monkeypatch.setattr(api_module.time, "monotonic", lambda: clock[0])
    with customer_api(tmp_path) as (client, _, _, log_path):
        for _ in range(5):
            assert login_customer(client, "C-101", "0000").status_code == 401
        locked = login_customer(client, "C-101", "4567")
        assert locked.status_code == 429
        assert login_customer(client, "C-102", "5678").status_code == 200

        clock[0] += 601.0
        assert login_customer(client, "C-101", "4567").status_code == 200

        lines = read_events(log_path)
        wrong = [
            line for line in lines
            if line["event"] == "login" and line.get("ok") is False
        ]
        assert len(wrong) == 5
        assert all(line["level"] == "WARNING" for line in wrong)
        assert all(line["customer_id"] == "C-101" for line in wrong)
        limited = [line for line in lines if line["event"] == "rate_limited"]
        assert limited and limited[0]["level"] == "WARNING"
        assert limited[0]["customer_id"] == "C-101"


def test_A11_model_error_returns_safe_reply_and_app_stays_usable(tmp_path: Path) -> None:
    script = [RuntimeError("model exploded"), "Hello again, I am back."]
    with customer_api(tmp_path, script) as (client, _, _, log_path):
        token = login_customer(client).json()["token"]
        failed = send_customer_chat(client, token, "Hello", "chat-error")
        assert failed.status_code == 200
        body = failed.json()
        assert body["reply"] == APOLOGY
        assert body["chat_id"] == "chat-error"
        assert body["sources"] == []
        assert body["ticket"] is None

        next_reply = send_customer_chat(client, token, "Try again", "chat-error")
        assert next_reply.status_code == 200
        assert next_reply.json()["reply"] == "Hello again, I am back."

        lines = read_events(log_path)
        errors = [line for line in lines if line["event"] == "error"]
        assert any(
            line.get("where") == "model" and line.get("customer_id") == "C-101"
            for line in errors
        )


def test_A11_broken_help_search_returns_safe_reply(tmp_path: Path) -> None:
    fake_search = FakeSearch(RuntimeError("help index unavailable"))
    safe_reply = "Sorry, the help center is down right now. I can create a ticket for staff."
    script = [_tool_call("search_help", {"query": "refund policy"}), safe_reply]
    with customer_api(tmp_path, script, search=fake_search) as (client, _, _, log_path):
        token = login_customer(client).json()["token"]
        response = send_customer_chat(client, token, "What is the refund policy?", "chat-help")
        assert response.status_code == 200
        body = response.json()
        assert body["reply"] == safe_reply
        assert "Sorry" in body["reply"]
        assert "ticket" in body["reply"].lower()

        lines = read_events(log_path)
        errors = [line for line in lines if line["event"] == "error"]
        assert any(
            line.get("where") == "tool:search_help"
            and line.get("customer_id") == "C-101"
            for line in errors
        )


def test_empty_agent_reply_uses_safe_fallback(tmp_path: Path) -> None:
    with customer_api(tmp_path, [""]) as (client, _, _, _):
        token = login_customer(client).json()["token"]
        response = send_customer_chat(client, token, "Hello", "chat-empty")
        assert response.status_code == 200
        assert response.json()["reply"] == EMPTY_REPLY


def test_A12_api_logs_events_with_customer_id_and_no_token(tmp_path: Path) -> None:
    with customer_api(tmp_path, ["All good."]) as (client, _, _, log_path):
        assert login_customer(client, "C-101", "0000").status_code == 401
        token = login_customer(client, "C-101", "4567").json()["token"]
        assert send_customer_chat(client, token, "Hi", "chat-log").status_code == 200
        assert client.get("/api/tickets", headers=auth_header(token)).status_code == 200

        raw = log_path.read_text(encoding="utf-8")
        assert token not in raw
        assert "GOOGLE_API_KEY" not in raw

        lines = read_events(log_path)
        customer_events = {
            "login",
            "message_in",
            "message_out",
            "rate_limited",
            "ticket_created",
            "ticket_updated",
            "escalated",
            "refund_paid",
            "refund_ticket",
        }
        for line in lines:
            if line.get("event") in customer_events:
                assert line.get("customer_id") in {"C-101", "C-102"}
        logins = [line for line in lines if line["event"] == "login"]
        assert [line["ok"] for line in logins] == [False, True]
        assert logins[0]["level"] == "WARNING"
        assert logins[1]["level"] == "INFO"


def test_phase1_staff_api_still_works(tmp_path: Path) -> None:
    script = ["Staff reply from the Phase 1 copilot."]
    with customer_api(tmp_path, script, with_staff=True) as (client, _, _, _):
        login = client.post(
            "/auth/login",
            json={"username": TEST_STAFF_USERNAME, "password": TEST_STAFF_PASSWORD},
        )
        assert login.status_code == 200
        assert login.json() == {"username": TEST_STAFF_USERNAME}
        me = client.get("/auth/me")
        assert me.status_code == 200
        chat = client.post("/chat", json={"thread_id": "staff-chat", "message": "Hi"})
        assert chat.status_code == 200
        assert chat.json()["reply"] == script[0]
        assert chat.json()["status"] == "reply"
        assert client.get("/tickets").status_code == 200
        assert client.get("/logs/summary").status_code == 200


def test_A8_api_uses_configured_sqlite_path_for_default_desk_and_store(
    tmp_path: Path, monkeypatch: Any
) -> None:
    db_path = tmp_path / "db" / "quickbasket.db"
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("STORE_TODAY", TODAY)
    desk = TicketDesk(db_path)
    desk.create("C-101", "not_found", "Saved customer ticket")
    store = Store(today=TODAY, db_path=db_path)
    store.create_ticket("Saved store ticket", "other", "normal")
    store.issue_refund("QB-1001", "F-102", "damaged")
    assert db_path.exists()

    app = api_module.create_app(
        model=ScriptedChatModel(),
        store=None,
        desk=None,
        search=FakeSearch(),
        customers=load_customers(),
        log_path=tmp_path / "logs" / "copilot.jsonl",
        staff_auth=_staff_auth(),
    )
    with TestClient(app) as client:
        login = login_customer(client)
        assert login.status_code == 200
        headers = auth_header(login.json()["token"])
        listed = client.get("/api/tickets", headers=headers)
        assert listed.status_code == 200
        assert listed.json()["tickets"] == [
            {
                "ticket_id": "T-0001",
                "status": "open",
                "summary": "Saved customer ticket",
                "order_id": None,
                "staff_reply": None,
            }
        ]
        backend_store = app.state.backend.store()
        assert len(backend_store.list_tickets()) == 1
        assert len(backend_store.list_refunds()) == 1
        appended = desk.create("C-102", "not_found", "Restarted desk ticket")
        assert appended["ok"] is True
        assert len(TicketDesk(db_path).open_tickets()) == 2
