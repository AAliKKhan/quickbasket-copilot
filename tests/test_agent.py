"""Tests for copilot/agent.py: tools, instructions, memory, safety and chat logs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from copilot.agent import TOOL_NAMES, build_agent
from copilot.store import Store
from tests.fakes import ScriptedChatModel

TODAY = "2026-12-21"
ROOT = Path(__file__).resolve().parents[1]


def tool_call_message(name: str, args: dict[str, Any], call_id: str = "call_1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


def make_agent(
    tmp_path: Path,
    script: list[Any],
    *,
    store: Store | None = None,
    thread_id: str = "chat-1",
    model: ScriptedChatModel | None = None,
) -> tuple[Any, ScriptedChatModel, Store, Path, dict[str, Any]]:
    chat_model = model if model is not None else ScriptedChatModel(script=script)
    the_store = store if store is not None else Store(today=TODAY)
    log_path = tmp_path / "logs" / "copilot.jsonl"
    agent = build_agent(chat_model, the_store, log_path=log_path)
    config = {"configurable": {"thread_id": thread_id}}
    return agent, chat_model, the_store, log_path, config


def send(agent: Any, text: str, config: dict[str, Any]) -> Any:
    return agent.invoke({"messages": [HumanMessage(content=text)]}, config=config)


def reply_text(result: Any) -> str:
    last = result["messages"][-1]
    assert isinstance(last, AIMessage)
    return str(last.content)


def tool_results(model: ScriptedChatModel, name: str) -> list[ToolMessage]:
    seen: dict[str, ToolMessage] = {}
    for call in model.calls:
        for message in call:
            if (
                isinstance(message, ToolMessage)
                and message.name == name
                and message.tool_call_id not in seen
            ):
                seen[message.tool_call_id] = message
    return list(seen.values())


def read_log(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def test_R24a_tool_names_are_exact_and_only_those_five_are_bound(tmp_path: Path) -> None:
    assert TOOL_NAMES == [
        "get_order",
        "find_products",
        "check_refund",
        "issue_refund",
        "create_ticket",
    ]
    agent, model, _, _, config = make_agent(tmp_path, ["Hello! How can I help?"])
    send(agent, "Hi", config)
    assert model.bound_tools
    for names in model.bound_tools:
        assert len(names) == 5
        assert sorted(names) == sorted(TOOL_NAMES)


def test_R24b_get_order_gives_the_model_the_order_with_a_masked_phone(
    tmp_path: Path,
) -> None:
    agent, model, _, _, config = make_agent(
        tmp_path,
        [
            tool_call_message("get_order", {"order_id": "qb 1001"}),
            "Order QB-1001 is delivered to Ayesha Siddiqui.",
        ],
    )
    send(agent, "Check order qb 1001", config)
    order = json.loads(model.last_tool_result("get_order").content)
    assert order["order_id"] == "QB-1001"
    assert order["customer_name"] == "Ayesha Siddiqui"
    assert order["phone"] == "0300-*****67"
    assert order["status"] == "delivered"
    assert order["items"][0]["sku"] == "F-102"


def test_R24b_get_order_says_not_found_for_an_unknown_order(tmp_path: Path) -> None:
    agent, model, _, _, config = make_agent(
        tmp_path,
        [
            tool_call_message("get_order", {"order_id": "QB-9999"}),
            "I could not find that order.",
        ],
    )
    send(agent, "Check QB-9999", config)
    content = str(model.last_tool_result("get_order").content)
    assert "not found" in content.lower()


def test_R24c_find_products_returns_a_short_list_of_products(tmp_path: Path) -> None:
    agent, model, store, _, config = make_agent(
        tmp_path,
        [
            tool_call_message("find_products", {"query": "milk"}),
            "Fresh milk (1 litre) is Rs 260 and in stock.",
        ],
    )
    send(agent, "Do you have milk?", config)
    products = json.loads(model.last_tool_result("find_products").content)
    assert isinstance(products, list)
    assert len(products) <= 5
    assert len(products) == len(store.find_products("milk"))
    milk = next(item for item in products if item["sku"] == "F-102")
    assert milk["name"] == "Fresh milk (1 litre)"
    assert {"sku", "name", "category", "price", "in_stock"} <= set(milk)


def test_R24d_check_refund_reports_eligibility_and_amount(tmp_path: Path) -> None:
    agent, model, _, _, config = make_agent(
        tmp_path,
        [
            tool_call_message(
                "check_refund",
                {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"},
                "call_ok",
            ),
            tool_call_message(
                "check_refund",
                {"order_id": "QB-1001", "sku": "F-102", "reason": "bogus"},
                "call_bad",
            ),
            "Done checking.",
        ],
    )
    send(agent, "Can I get a refund for the damaged milk?", config)
    eligible, refused = (
        json.loads(message.content) for message in tool_results(model, "check_refund")
    )
    assert eligible["eligible"] is True
    assert eligible["amount"] == 520
    assert eligible["message"]
    assert refused["eligible"] is False
    assert refused["amount"] == 0
    assert "bogus" in refused["message"]


def test_R24e_issue_refund_returns_the_refund_or_the_error(tmp_path: Path) -> None:
    agent, model, _, _, config = make_agent(
        tmp_path,
        [
            tool_call_message(
                "issue_refund",
                {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"},
                "call_ok",
            ),
            tool_call_message(
                "issue_refund",
                {"order_id": "QB-1005", "sku": "G-202", "reason": "damaged"},
                "call_bad",
            ),
            "Done processing.",
        ],
    )
    send(agent, "Please refund the damaged milk on QB-1001", config)
    paid, failed = (
        json.loads(message.content) for message in tool_results(model, "issue_refund")
    )
    assert paid == {"ok": True, "refund_id": "RF-0001", "amount": 520}
    assert failed["ok"] is False
    assert "error" in failed and failed["error"]


def test_R24f_create_ticket_returns_the_ticket_or_the_error(tmp_path: Path) -> None:
    agent, model, _, _, config = make_agent(
        tmp_path,
        [
            tool_call_message(
                "create_ticket",
                {
                    "summary": "Customer wants to cancel order QB-1006 before packing.",
                    "category": "order_status",
                    "priority": "normal",
                    "order_id": "QB-1006",
                },
                "call_ok",
            ),
            tool_call_message(
                "create_ticket",
                {"summary": "Something odd", "category": "bogus", "priority": "low"},
                "call_bad",
            ),
            "Done with tickets.",
        ],
    )
    send(agent, "Please cancel my order", config)
    created, failed = (
        json.loads(message.content) for message in tool_results(model, "create_ticket")
    )
    assert created == {"ok": True, "ticket_id": "T-0001"}
    assert failed["ok"] is False
    assert "error" in failed and failed["error"]


def test_R25a_instructions_carry_the_policies_and_behaviour_rules(tmp_path: Path) -> None:
    agent, model, _, _, config = make_agent(tmp_path, ["Hello!"])
    send(agent, "Hi", config)
    system = model.calls[0][0]
    assert isinstance(system, SystemMessage)
    text = str(system.content)
    policy_lines = (
        "Delivery fee is Rs 150.",
        "Cash on delivery, or card on delivery.",
        'An order can be cancelled while it is "placed".',
        "A member of staff approves every refund before it is paid.",
        "Support hours: 9:00 AM to 11:00 PM, every day.",
    )
    behaviour_lines = (
        "Use the tools for every order fact and never invent order details.",
        "Always call check_refund before you promise a refund.",
        "Reply in the customer's language: English, Urdu or Roman Urdu.",
        "Only talk about QuickBasket.",
        "When you cannot solve a problem, create a ticket for staff.",
    )
    for line in policy_lines + behaviour_lines:
        assert line in text


def test_R26a_the_same_chat_remembers_earlier_messages(tmp_path: Path) -> None:
    agent, model, _, _, config = make_agent(
        tmp_path, ["Nice to meet you, Ali.", "Your name is Ali."]
    )
    send(agent, "My name is Ali.", config)
    result = send(agent, "What is my name?", config)
    assert reply_text(result) == "Your name is Ali."

    second_call = model.calls[1]
    texts = [str(message.content) for message in second_call]
    assert "My name is Ali." in texts
    assert "Nice to meet you, Ali." in texts
    assert texts[-1] == "What is my name?"


def test_R26b_different_chats_share_nothing(tmp_path: Path) -> None:
    agent, model, _, _, config = make_agent(tmp_path, ["Nice to meet you, Ali.", "Hello!"])
    send(agent, "My name is Ali.", config)
    other_config = {"configurable": {"thread_id": "chat-2"}}
    send(agent, "What is my name?", other_config)

    second_call = model.calls[1]
    texts = [str(message.content) for message in second_call]
    assert "My name is Ali." not in texts
    assert "Nice to meet you, Ali." not in texts
    assert texts[-1] == "What is my name?"


def test_R29a_app_files_have_no_model_names_or_api_keys(tmp_path: Path) -> None:
    expected_files = {"store.py", "safety.py", "logs.py", "agent.py"}
    app_files = [
        path
        for path in sorted((ROOT / "copilot").glob("*.py"))
        if path.name not in ("config.py", "__init__.py")
    ]
    assert expected_files <= {path.name for path in app_files}

    forbidden_text = (
        "llama",
        "gemini",
        "gpt-",
        "claude",
        "qwen",
        "mistral",
        "deepseek",
        "init_chat_model",
    )
    forbidden_patterns = (
        re.compile(r"gsk_[A-Za-z0-9]{8,}"),
        re.compile(r"AIza[0-9A-Za-z_\-]{10,}"),
        re.compile(r"sk-[A-Za-z0-9]{10,}"),
    )
    for path in app_files:
        source = path.read_text(encoding="utf-8")
        lowered = source.lower()
        for word in forbidden_text:
            assert word not in lowered, f"{word!r} found in {path.name}"
        for pattern in forbidden_patterns:
            assert pattern.search(source) is None, f"API key found in {path.name}"

    agent, model, _, _, config = make_agent(tmp_path, ["Hello!"])
    send(agent, "Hi", config)
    assert model.bound_tools
    assert model.calls


def test_L3a_a_chat_logs_message_in_tool_call_and_message_out(tmp_path: Path) -> None:
    question = "Who is the customer on QB-1001?"
    agent, _, _, log_path, config = make_agent(
        tmp_path,
        [
            tool_call_message("get_order", {"order_id": "QB-1001"}),
            "Order QB-1001 was delivered.",
        ],
        thread_id="chat-9",
    )
    send(agent, question, config)
    lines = read_log(log_path)
    assert [line["event"] for line in lines] == ["message_in", "tool_call", "message_out"]
    assert [line["level"] for line in lines] == ["INFO", "INFO", "INFO"]
    assert all(line["thread_id"] == "chat-9" for line in lines)

    message_in, tool_call, message_out = lines
    assert message_in["text"] == question
    assert message_in["chars"] == len(question)
    assert tool_call["tool"] == "get_order"
    assert tool_call["args"] == {"order_id": "QB-1001"}
    assert message_out["text"] == "Order QB-1001 was delivered."


def test_L4d_a_long_customer_message_is_logged_cut_to_500_with_full_chars(
    tmp_path: Path,
) -> None:
    long_text = "a" * 700
    agent, _, _, log_path, config = make_agent(tmp_path, ["Sorry, I did not get that."])
    send(agent, long_text, config)
    message_in = read_log(log_path)[0]
    assert message_in["event"] == "message_in"
    assert len(message_in["text"]) == 500
    assert message_in["chars"] == 700


def test_L5a_a_successful_tool_call_is_logged_with_tool_args_ok_and_ms(
    tmp_path: Path,
) -> None:
    agent, _, _, log_path, config = make_agent(
        tmp_path,
        [
            tool_call_message("find_products", {"query": "milk"}),
            "Fresh milk (1 litre) is available.",
        ],
    )
    send(agent, "Do you have milk?", config)
    tool_line = next(line for line in read_log(log_path) if line["event"] == "tool_call")
    assert tool_line["level"] == "INFO"
    assert tool_line["tool"] == "find_products"
    assert tool_line["args"] == {"query": "milk"}
    assert tool_line["ok"] is True
    assert isinstance(tool_line["ms"], int) and tool_line["ms"] >= 0
