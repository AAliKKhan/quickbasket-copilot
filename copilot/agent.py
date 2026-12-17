"""The QuickBasket support agent: tools, instructions, memory and chat logging."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, ToolErrorMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool, tool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.config import get_config

from copilot.logs import log_event
from copilot.store import Store

TOOL_NAMES: list[str] = [
    "get_order",
    "find_products",
    "check_refund",
    "issue_refund",
    "create_ticket",
]

BEHAVIOUR_RULES = """You are the QuickBasket support copilot for QuickBasket support staff. \
QuickBasket is an online grocery and home store in Karachi. Help staff answer customers \
quickly and correctly using the store's real data.

Rules:
- Use the tools for every order fact and never invent order details. \
Check the order with get_order before you say anything about its status, items, \
customer or delivery.
- Always call check_refund before you promise a refund.
- Reply in the customer's language: English, Urdu or Roman Urdu.
- Only talk about QuickBasket.
- When you cannot solve a problem, create a ticket for staff."""


def _policies_path(data_dir: Path) -> Path:
    for candidate in (
        data_dir / "policies.md",
        Path(__file__).resolve().parents[1] / "data" / "policies.md",
    ):
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"policies.md was not found in {data_dir}.")


def _build_system_prompt(data_dir: Path) -> str:
    policies = _policies_path(data_dir).read_text(encoding="utf-8").strip()
    return f"{BEHAVIOUR_RULES}\n\nStore policies:\n{policies}"


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _make_tools(store: Store) -> list[BaseTool]:
    """Build the five tools, each a thin call to the store method of the same name."""

    @tool
    def get_order(order_id: str) -> str:
        """Look up one QuickBasket order by its order ID.

        Use this before answering any question about an order's status, items,
        customer, area or delivery dates. order_id is the order number the customer
        gave, in any form such as "qb 1001" or "QB-1001". Returns the order as
        JSON, or a "not found" message.
        """
        order = store.get_order(order_id)
        if order is None:
            return f"Order {order_id} was not found."
        return _dumps(order)

    @tool
    def find_products(query: str) -> str:
        """Search the QuickBasket product list by name or category.

        Use this to check prices, stock and SKUs before telling a customer about a
        product. query is a product name, part of a name or a category such as
        "milk" or "electronics". Returns at most 5 products as JSON.
        """
        return _dumps(store.find_products(query))

    @tool
    def check_refund(order_id: str, sku: str, reason: str) -> str:
        """Check whether one item line of a delivered order can be refunded, and how much.

        Use this before promising a refund to a customer; it never moves money.
        order_id is the customer's order ID, sku is the product code from the order
        (like "F-102") and reason is one of: damaged, wrong_item, missing, expired,
        not_working, changed_mind. Returns JSON with eligible, amount and message.
        """
        return _dumps(store.check_refund(order_id, sku, reason))

    @tool
    def issue_refund(order_id: str, sku: str, reason: str) -> str:
        """Pay a refund for one item line of a delivered order.

        Use this only after check_refund says the item is eligible and the customer
        wants the refund. order_id is the customer's order ID, sku is the product
        code from the order (like "F-102") and reason is one of: damaged,
        wrong_item, missing, expired, not_working, changed_mind. Returns JSON with
        ok, refund_id and amount, or ok false and an error.
        """
        return _dumps(store.issue_refund(order_id, sku, reason))

    @tool
    def create_ticket(
        summary: str, category: str, priority: str, order_id: str | None = None
    ) -> str:
        """Create a support ticket for the staff when the copilot cannot solve the problem.

        Use this for cancellations, complaints, delivery problems or anything you
        cannot finish in chat. summary is one short line describing the problem,
        category is one of: order_status, refund, delivery_problem,
        product_question, complaint, other, priority is one of: low, normal, high,
        urgent, and order_id is the related order ID when there is one. Returns JSON
        with ok and ticket_id, or ok false and an error.
        """
        return _dumps(store.create_ticket(summary, category, priority, order_id))

    return [get_order, find_products, check_refund, issue_refund, create_ticket]


def _message_text(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "".join(parts)
    return str(content or "")


def _current_thread_id() -> str | None:
    try:
        config = get_config()
    except RuntimeError:
        return None
    configurable = config.get("configurable", {}) if isinstance(config, dict) else {}
    thread_id = configurable.get("thread_id")
    return str(thread_id) if thread_id is not None else None


class _CopilotLogMiddleware(AgentMiddleware):
    """Logs customer messages, copilot replies and every tool call."""

    def __init__(self, log_path: str | Path) -> None:
        super().__init__()
        self.log_path = Path(log_path)

    def before_agent(self, state: Any, runtime: Any) -> None:
        messages = state.get("messages", [])
        if messages and isinstance(messages[-1], HumanMessage):
            text = _message_text(messages[-1])
            log_event(
                self.log_path,
                "message_in",
                thread_id=_current_thread_id(),
                text=text,
                chars=len(text),
            )
        return None

    def after_agent(self, state: Any, runtime: Any) -> None:
        messages = state.get("messages", [])
        if messages and isinstance(messages[-1], AIMessage):
            text = _message_text(messages[-1])
            if text:
                log_event(
                    self.log_path,
                    "message_out",
                    thread_id=_current_thread_id(),
                    text=text,
                )
        return None

    def wrap_tool_call(
        self, request: Any, handler: Callable[[Any], Any]
    ) -> ToolMessage | Any:
        tool_name = str(request.tool_call["name"])
        args = request.tool_call.get("args", {})
        started = time.perf_counter()
        try:
            result = handler(request)
        except Exception as error:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            log_event(
                self.log_path,
                "error",
                level="ERROR",
                thread_id=_current_thread_id(),
                where=f"tool:{tool_name}",
                error=f"{type(error).__name__}: {error}",
            )
            log_event(
                self.log_path,
                "tool_call",
                thread_id=_current_thread_id(),
                tool=tool_name,
                args=args,
                ok=False,
                ms=elapsed_ms,
            )
            raise
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        failed = isinstance(result, ToolMessage) and result.status == "error"
        log_event(
            self.log_path,
            "tool_call",
            thread_id=_current_thread_id(),
            tool=tool_name,
            args=args,
            ok=not failed,
            ms=elapsed_ms,
        )
        return result


def _tool_error_middleware(log_path: Path) -> ToolErrorMiddleware:
    """Turn a broken tool into a polite error message for the model (R28)."""

    def on_error(error: Exception, request: Any) -> str:
        tool_name = str(request.tool_call["name"])
        log_event(
            log_path,
            "error",
            level="ERROR",
            thread_id=_current_thread_id(),
            where=f"tool:{tool_name}",
            error=f"{type(error).__name__}: {error}",
        )
        return (
            f"The tool {tool_name} failed with {type(error).__name__}. "
            "Apologise to the customer and offer to create a ticket for staff."
        )

    return ToolErrorMiddleware(on_error)


def build_agent(
    model: BaseChatModel,
    store: Store,
    checkpointer: BaseCheckpointSaver | None = None,
    log_path: str | Path = "logs/copilot.jsonl",
) -> Any:
    """Build the support agent around the given chat model and store.

    The agent gets the five store tools, the policies and behaviour rules, chat
    memory (an in-memory saver when no checkpointer is given) and event logging.
    A tool that breaks becomes an apology and a ticket offer, never a crash.
    """
    log_file = Path(log_path)
    return create_agent(
        model,
        tools=_make_tools(store),
        system_prompt=_build_system_prompt(store.data_dir),
        middleware=[_CopilotLogMiddleware(log_file), _tool_error_middleware(log_file)],
        checkpointer=checkpointer if checkpointer is not None else InMemorySaver(),
    )
