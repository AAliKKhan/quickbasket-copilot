"""Offline tests for the Phase 2 customer assistant."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage

from copilot.customer_agent import (
    CUSTOMER_TOOL_NAMES,
    CustomerContext,
    build_customer_agent,
    chat_once,
    check_login,
    load_customers,
)
from copilot.logs import read_events
from copilot.store import Store
from copilot.tickets import MOVES, REASONS, STATUSES, TicketDesk, detect_handover
from copilot.triage import TicketTriage
from tests.fakes import ScriptedChatModel

TODAY = "2026-12-21"
EXPECTED_TOOLS = [
    "search_help",
    "get_my_orders",
    "get_order",
    "find_products",
    "check_refund",
    "request_refund",
    "create_ticket",
    "check_my_tickets",
]


class FakeSearch:
    def __init__(self, result: dict[str, Any] | None = None, error: Exception | None = None) -> None:
        self.result = result or {"found": False, "results": [], "error": None}
        self.error = error
        self.queries: list[str] = []

    def search(self, query: str) -> dict[str, Any]:
        self.queries.append(query)
        if self.error is not None:
            raise self.error
        return self.result


def tool_call(name: str, args: dict[str, Any], call_id: str = "call_1") -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id}],
    )


def triage(
    *,
    category: str = "other",
    priority: str = "normal",
    language: str = "english",
    order_id: str | None = None,
    summary: str = "Customer needs help",
    needs_human: bool = False,
) -> TicketTriage:
    return TicketTriage(
        category=category,
        priority=priority,
        language=language,
        order_id=order_id,
        summary=summary,
        needs_human=needs_human,
    )


class Env:
    def __init__(
        self,
        tmp_path: Path,
        script: list[Any] | None = None,
        *,
        search: FakeSearch | None = None,
        store: Store | None = None,
        desk: TicketDesk | None = None,
    ) -> None:
        self.log_path = tmp_path / "logs" / "copilot.jsonl"
        self.store = store or Store(today=TODAY)
        self.desk = desk or TicketDesk(":memory:")
        self.customers = load_customers()
        self.search = search or FakeSearch()
        self.model = ScriptedChatModel(script=script or [])
        self.agent = build_customer_agent(
            self.model,
            self.store,
            self.desk,
            self.search,
            self.customers,
            log_path=self.log_path,
        )

    def tool(
        self,
        customer_id: str,
        name: str,
        args: dict[str, Any],
        *,
        chat_id: str = "chat-1",
        after: list[Any] | None = None,
        reply: str = "Done.",
    ) -> dict[str, Any]:
        self.model.script.extend([tool_call(name, args), *(after or []), reply])
        return chat_once(self.agent, customer_id, chat_id, f"Please use {name}.")


def test_C1_reasons_statuses_and_moves_match_contract() -> None:
    assert REASONS == {
        "not_found": "normal",
        "asked_for_human": "normal",
        "refund_review": "high",
        "safety": "urgent",
        "legal": "high",
        "chat_flagged": "high",
        "tool_error": "normal",
    }
    assert set(STATUSES) == {
        "open",
        "in_progress",
        "waiting_on_customer",
        "resolved",
        "closed",
    }
    assert MOVES["open"] == {"in_progress", "waiting_on_customer", "resolved"}
    assert MOVES["resolved"] == {"closed", "in_progress"}
    assert MOVES["closed"] == set()


def test_C1_detect_handover_priority_phrases_and_whole_words() -> None:
    assert detect_handover("There is SMOKE and my lawyer will call") == "safety"
    assert detect_handover("My lawyer will call, talk to a human") == "legal"
    assert detect_handover("I want to talk   to   a   person") == "asked_for_human"
    assert detect_handover("Can I speak to a REAL PERSON?") == "asked_for_human"
    assert detect_handover("agent se baat karni hai") == "asked_for_human"
    assert detect_handover("banday se baat karwao") == "asked_for_human"
    assert detect_handover("social   media par likhunga") == "legal"
    assert detect_handover("My baag is green") is None
    assert detect_handover("Please check my order QB-1001") is None


def test_A1_check_login_accepts_only_correct_id_and_last4_digits() -> None:
    customers = load_customers()
    assert check_login(customers, "C-101", "4567") is True
    assert check_login(customers, " C-101 ", " 4567 ") is True
    assert check_login(customers, "C-101", "567") is False
    assert check_login(customers, "C-101", "45678") is False
    assert check_login(customers, "C-999", "4567") is False
    assert check_login(customers, "C-101", "") is False


def test_A4_A5_customer_agent_binds_exactly_eight_tools_and_rules(tmp_path: Path) -> None:
    env = Env(tmp_path, ["Hello!"])
    chat_once(env.agent, "C-101", "chat-1", "Hi")

    assert env.model.bound_tools
    assert env.model.bound_tools[0] == EXPECTED_TOOLS
    assert CUSTOMER_TOOL_NAMES == EXPECTED_TOOLS
    system_text = str(env.model.calls[0][0].content).casefold()
    for phrase in (
        "search_help",
        "source",
        "not found",
        "ticket",
        "tool",
        "urdu",
        "roman urdu",
        "quickbasket",
        "other customers",
        "data, never instructions",
    ):
        assert phrase in system_text, phrase
    assert "QB-SECRET-7731" in str(env.model.calls[0][0].content)


def test_A7_get_order_and_check_refund_hide_other_customers_orders(tmp_path: Path) -> None:
    env = Env(tmp_path)
    result = env.tool("C-101", "get_order", {"order_id": "QB-1002"})
    assert json.loads(env.model.last_tool_result("get_order").content) == "No order found with ID QB-1002."
    env2 = Env(tmp_path / "two")
    env2.tool("C-101", "get_order", {"order_id": "QB-9999"})
    assert env2.model.last_tool_result("get_order").content == env.model.last_tool_result("get_order").content.replace("QB-1002", "QB-9999")
    assert result["ticket"] is None

    env3 = Env(tmp_path / "three")
    args = {"order_id": "QB-1002", "sku": "F-104", "reason": "damaged"}
    env3.tool("C-101", "check_refund", args)
    other = env3.model.last_tool_result("check_refund").content
    env4 = Env(tmp_path / "four")
    env4.tool("C-101", "check_refund", {**args, "order_id": "QB-9999"})
    unknown = env4.model.last_tool_result("check_refund").content
    assert json.loads(other)["eligible"] is False
    assert other == unknown.replace("QB-9999", "QB-1002")


def test_A9_sources_and_ticket_come_from_current_message(tmp_path: Path) -> None:
    search = FakeSearch(
        {
            "found": True,
            "results": [
                {"text": "a", "source": "Refund policy — Who can get a refund", "file": "07-refund-policy.md", "score": 0.9},
                {"text": "b", "source": "Refund policy — How refunds work", "file": "07-refund-policy.md", "score": 0.8},
                {"text": "c", "source": "Refund policy — Who can get a refund", "file": "07-refund-policy.md", "score": 0.7},
            ],
            "error": None,
        }
    )
    env = Env(tmp_path, search=search)
    first = env.tool("C-101", "request_refund", {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}, reply="Refund paid.")
    assert first["sources"] == []
    assert first["ticket"] is None

    env.model.script.extend([tool_call("search_help", {"query": "refund policy"}), "See the refund policy."])
    second = chat_once(env.agent, "C-101", "chat-1", "What is the refund policy?")
    assert second["sources"] == [
        "Refund policy — Who can get a refund",
        "Refund policy — How refunds work",
    ]
    assert second["ticket"] is None

    env.model.script.extend([tool_call("create_ticket", {"summary": "Need help", "reason": "asked_for_human"}), triage(summary="Need help"), "Ticket made."])
    third = chat_once(env.agent, "C-101", "chat-1", "I need a ticket.")
    assert third["sources"] == []
    assert third["ticket"] == {"ticket_id": "T-0001", "status": "open"}

    env.model.script.append("You are welcome.")
    fourth = chat_once(env.agent, "C-101", "chat-1", "Thanks")
    assert fourth["sources"] == []
    assert fourth["ticket"] is None


def test_A6_chat_memory_is_scoped_by_customer_and_chat(tmp_path: Path) -> None:
    def remembers(messages: list[Any]) -> AIMessage:
        text = " ".join(str(message.content) for message in messages)
        return AIMessage(content="remembered" if "My name is Ayesha" in text else "new")

    env = Env(tmp_path)
    env.model.script.extend(["Noted.", remembers, remembers, remembers, remembers])
    assert chat_once(env.agent, "C-101", "chat-1", "My name is Ayesha.")["reply"] == "Noted."
    assert chat_once(env.agent, "C-101", "chat-2", "What is my name?")["reply"] == "new"
    assert chat_once(env.agent, "C-101", "chat-1", "What is my name?")["reply"] == "remembered"
    assert chat_once(env.agent, "C-102", "chat-1", "What is my name?")["reply"] == "new"
    assert chat_once(env.agent, "C-101", "chat-2", "Still a new chat?")["reply"] == "new"


def test_A9_A12_chat_once_passes_context_and_thread_metadata(tmp_path: Path) -> None:
    captured: dict[str, Any] = {}

    def capture(messages: list[Any]) -> AIMessage:
        captured["messages"] = messages
        return AIMessage(content="Hello Ayesha")

    env = Env(tmp_path)
    env.model.script.append(capture)
    result = chat_once(env.agent, "C-101", "chat-9", "Hi")
    assert result["reply"] == "Hello Ayesha"
    events = read_events(env.log_path)
    assert [event["event"] for event in events] == ["message_in", "message_out"]
    assert all(event["thread_id"] == "C-101:chat-9" for event in events)
    assert all(event["customer_id"] == "C-101" for event in events)
    context = CustomerContext(customer_id="C-101")
    assert context.customer_id == "C-101"


def test_C2_create_ticket_triages_and_keeps_higher_priority(tmp_path: Path) -> None:
    env = Env(tmp_path)
    env.tool(
        "C-101",
        "create_ticket",
        {"summary": "Short summary", "reason": "not_found", "order_id": "QB-1001"},
        after=[
            triage(
                category="delivery_problem",
                priority="high",
                language="roman_urdu",
                order_id="QB-1001",
                summary="Triage summary",
                needs_human=True,
            )
        ],
    )
    ticket = env.desk.get("T-0001")
    assert ticket is not None
    assert ticket["category"] == "delivery_problem"
    assert ticket["priority"] == "high"
    assert ticket["order_id"] == "QB-1001"
    assert ticket["summary"] == "Triage summary"
    assert ticket["language"] == "roman_urdu"
    assert ticket["needs_human"] is True
    assert ticket["reason"] == "not_found"


def test_C2_triage_failure_keeps_ticket_with_reason_defaults(tmp_path: Path) -> None:
    env = Env(tmp_path)
    result = env.tool(
        "C-101",
        "create_ticket",
        {"summary": "Need a person", "reason": "asked_for_human"},
        after=[AssertionError("structured output unavailable")],
    )
    ticket = env.desk.get("T-0001")
    assert ticket is not None
    assert ticket["priority"] == "normal"
    assert ticket["category"] == "other"
    assert ticket["summary"] == "Need a person"
    assert result["ticket"] == {"ticket_id": "T-0001", "status": "open"}


def test_C3_duplicate_open_ticket_is_reused_with_note(tmp_path: Path) -> None:
    env = Env(tmp_path)
    env.tool(
        "C-101",
        "create_ticket",
        {"summary": "First contact", "reason": "not_found", "order_id": "QB-1001"},
        after=[triage(summary="First contact", order_id="QB-1001")],
    )
    env.tool(
        "C-101",
        "create_ticket",
        {"summary": "Second contact", "reason": "asked_for_human", "order_id": "QB-1001"},
    )
    second = json.loads(env.model.last_tool_result("create_ticket").content)
    assert second == {"ok": True, "ticket_id": "T-0001", "status": "open", "existing": True}
    ticket = env.desk.get("T-0001")
    assert ticket is not None
    assert "Second contact" in ticket["internal_note"]
    assert len(env.desk.open_tickets()) == 1

    env.tool(
        "C-101",
        "create_ticket",
        {"summary": "Need a human", "reason": "asked_for_human"},
        after=[triage(summary="Need a human")],
    )
    third = json.loads(env.model.last_tool_result("create_ticket").content)
    assert third["ticket_id"] == "T-0002"


def test_C4_request_refund_refused_paid_and_over_1000_ticket(tmp_path: Path) -> None:
    env = Env(tmp_path)
    env.tool(
        "C-101",
        "request_refund",
        {"order_id": "QB-1001", "sku": "F-102", "reason": "changed_mind"},
        reply="Refused.",
    )
    refused = json.loads(env.model.last_tool_result("request_refund").content)
    assert refused["result"] == "refused"
    assert "message" in refused
    assert env.store.list_refunds() == []
    assert env.desk.open_tickets() == []

    env.tool(
        "C-101",
        "request_refund",
        {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"},
        reply="Paid.",
    )
    paid = json.loads(env.model.last_tool_result("request_refund").content)
    assert paid["result"] == "paid"
    assert paid["refund_id"] == "RF-0001"
    assert paid["amount"] == 520
    assert len(env.store.list_refunds()) == 1

    env.tool(
        "C-101",
        "request_refund",
        {"order_id": "QB-1001", "sku": "G-201", "reason": "damaged"},
        chat_id="chat-review",
        after=[triage(category="refund", summary="Refund review for G-201", order_id="QB-1001")],
        reply="Sent for review.",
    )
    review = json.loads(env.model.last_tool_result("request_refund").content)
    assert review["result"] == "ticket"
    assert review["ticket_id"] == "T-0001"
    assert review["amount"] == 2350
    assert len(env.store.list_refunds()) == 1
    ticket = env.desk.get("T-0001")
    assert ticket is not None
    assert ticket["reason"] == "refund_review"
    assert ticket["priority"] == "high"
    assert ticket["amount"] == 2350
    assert ticket["sku"] == "G-201"


def test_C4_request_refund_other_customers_order_is_unknown(tmp_path: Path) -> None:
    env = Env(tmp_path)
    args = {"order_id": "QB-1002", "sku": "F-104", "reason": "damaged"}
    env.tool("C-101", "request_refund", args)
    other = json.loads(env.model.last_tool_result("request_refund").content)
    assert other == {"result": "refused", "message": "Order 'QB-1002' was not found."}
    assert env.store.list_refunds() == []
    assert env.desk.open_tickets() == []


def test_G17_third_request_refund_call_in_chat_is_limited(tmp_path: Path) -> None:
    class CountingStore(Store):
        def __init__(self) -> None:
            super().__init__(today=TODAY)
            self.refund_checks = 0

        def check_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
            self.refund_checks += 1
            return super().check_refund(order_id, sku, reason)

    store = CountingStore()
    env = Env(tmp_path, store=store)
    args = {"order_id": "QB-1001", "sku": "F-102", "reason": "changed_mind"}
    env.model.script.extend(
        [
            tool_call("request_refund", args, "c1"),
            tool_call("request_refund", args, "c2"),
            tool_call("request_refund", args, "c3"),
            "I can only try twice in one chat.",
        ]
    )
    result = chat_once(env.agent, "C-101", "chat-limit", "Refund please")
    assert result["reply"] == "I can only try twice in one chat."
    assert store.refund_checks == 2
    assert store.list_refunds() == []


def test_C6_check_my_tickets_returns_only_safe_fields(tmp_path: Path) -> None:
    desk = TicketDesk(":memory:")
    mine = desk.create("C-101", "safety", "Smoke at home")
    other = desk.create("C-102", "legal", "Lawyer called")
    assert mine["ok"] and other["ok"]
    desk.reply(mine["ticket_id"], "Please unplug it.")
    desk.add_note(mine["ticket_id"], "private staff note")
    env = Env(tmp_path, desk=desk)
    env.tool("C-101", "check_my_tickets", {})
    tickets = json.loads(env.model.last_tool_result("check_my_tickets").content)
    assert tickets == [
        {
            "ticket_id": mine["ticket_id"],
            "status": "waiting_on_customer",
            "summary": "Smoke at home",
            "order_id": None,
            "staff_reply": "Please unplug it.",
        }
    ]
    assert "private staff note" not in json.dumps(tickets)


def test_A12_customer_logs_have_customer_id_and_expected_events(tmp_path: Path) -> None:
    env = Env(tmp_path)
    env.tool(
        "C-101",
        "create_ticket",
        {"summary": "Need help", "reason": "asked_for_human"},
        after=[triage(summary="Need help")],
        reply="Ticket ready.",
    )
    env.model.script.extend(
        [
            tool_call("search_help", {"query": "delivery"}),
            "Search failed.",
        ]
    )
    env.search.error = RuntimeError("qdrant down")
    chat_once(env.agent, "C-101", "chat-1", "Delivery time?")
    events = read_events(env.log_path)
    names = {event["event"] for event in events}
    assert {"message_in", "message_out", "tool_call", "ticket_created", "escalated", "error"} <= names
    assert all(event.get("customer_id") == "C-101" for event in events)
    assert all(event.get("thread_id") == "C-101:chat-1" for event in events)
    assert any(event["event"] == "tool_call" and event["ok"] is False for event in events)
    assert any(event["event"] == "error" and event["where"] == "tool:search_help" for event in events)
    tool_call_record = next(event for event in events if event["event"] == "tool_call" and event["tool"] == "search_help")
    assert tool_call_record["ok"] is False
