"""Shared copilot chat service and stream helpers for the terminal and API."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Callable

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command

from copilot.agent import _message_text, build_agent
from copilot.logs import log_event
from copilot.store import Store

APOLOGY = (
    "Sorry, something went wrong on my side. Please try again, "
    "or I can create a ticket for staff."
)


class InvalidDecisionError(ValueError):
    """Raised when a staff decision is not approve or reject."""


class NoPendingApprovalError(LookupError):
    """Raised when a thread has no refund waiting for staff approval."""


class ApprovalPendingError(RuntimeError):
    """Raised when a new chat message arrives while a refund is waiting."""


def tool_steps(message: AIMessage) -> list[str]:
    """Return one readable line for every tool call in an AI message."""
    lines: list[str] = []
    for call in message.tool_calls or []:
        name = call.get("name", "tool")
        args = json.dumps(call.get("args", {}), ensure_ascii=False)
        lines.append(f"  [tool] {name} {args}")
    return lines


def interrupt_actions(chunk: dict[str, Any]) -> list[dict[str, Any]]:
    """Return approval action requests from one stream update chunk."""
    interrupts = chunk.get("__interrupt__")
    if not interrupts:
        return []
    actions: list[dict[str, Any]] = []
    for item in interrupts:
        value = getattr(item, "value", None)
        if isinstance(value, dict):
            actions.extend(value.get("action_requests", []) or [])
    return actions


def collect_stream(
    agent: Any,
    payload: Any,
    config: dict[str, Any],
    print_fn: Callable[[str], None],
    seen_tool_ids: set[str],
) -> tuple[str, list[dict[str, Any]]]:
    """Print tool steps, collect the latest reply and any approval requests."""
    reply = ""
    actions: list[dict[str, Any]] = []
    for chunk in agent.stream(payload, config=config, stream_mode="updates"):
        if not isinstance(chunk, dict):
            continue
        requested = interrupt_actions(chunk)
        if requested:
            actions.extend(requested)
            continue
        for update in chunk.values():
            if not isinstance(update, dict):
                continue
            for message in update.get("messages", []) or []:
                if not isinstance(message, AIMessage):
                    continue
                if message.tool_calls:
                    marker = message.id or json.dumps(message.tool_calls, sort_keys=True)
                    if marker in seen_tool_ids:
                        continue
                    seen_tool_ids.add(marker)
                    for line in tool_steps(message):
                        print_fn(line)
                else:
                    reply_text = _message_text(message)
                    if reply_text:
                        reply = reply_text
    return reply, actions


def normalize_decision(raw: Any) -> str:
    """Return approve or reject, or raise InvalidDecisionError."""
    if not isinstance(raw, str):
        raise InvalidDecisionError("decision must be 'approve' or 'reject'.")
    key = raw.strip().casefold()
    if key in ("approve", "approved", "yes", "y"):
        return "approve"
    if key in ("reject", "rejected", "no", "n"):
        return "reject"
    raise InvalidDecisionError("decision must be 'approve' or 'reject'.")


def _decision_payload(decision: str, reason: str | None) -> dict[str, Any]:
    if decision == "approve":
        return {"type": "approve"}
    text = reason.strip() if isinstance(reason, str) else ""
    return {"type": "reject", "message": text or "rejected by staff"}


class ChatService:
    """Run copilot chat turns and staff approvals for one backend instance."""

    def __init__(
        self,
        model: Any,
        store: Store,
        log_path: str | Path = "logs/copilot.jsonl",
    ) -> None:
        self.store = store
        self.log_path = Path(log_path)
        self.agent = build_agent(model, store, log_path=self.log_path)
        self._pending: dict[str, list[dict[str, Any]]] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    def _lock_for(self, thread_id: str) -> threading.Lock:
        with self._locks_guard:
            lock = self._locks.get(thread_id)
            if lock is None:
                lock = threading.Lock()
                self._locks[thread_id] = lock
            return lock

    def _reply_response(self, thread_id: str, reply: str) -> dict[str, Any]:
        return {
            "thread_id": thread_id,
            "status": "reply",
            "reply": reply,
            "message": reply,
            "approval_required": False,
            "pending_refund": None,
            "pending_refunds": [],
            "pending": None,
        }

    def _pending_response(
        self, thread_id: str, pending: list[dict[str, Any]]
    ) -> dict[str, Any]:
        first = pending[0] if pending else None
        return {
            "thread_id": thread_id,
            "status": "pending_approval",
            "reply": None,
            "message": None,
            "approval_required": True,
            "pending_refund": first,
            "pending_refunds": pending,
            "pending": first,
        }

    def _pending_payload(self, action: dict[str, Any]) -> dict[str, Any]:
        args = action.get("args", {})
        if not isinstance(args, dict):
            args = {}
        name = str(action.get("name", "issue_refund"))
        payload: dict[str, Any] = {
            "tool": name,
            "name": name,
            "args": dict(args),
            "description": str(action.get("description", "")),
        }
        for key in ("order_id", "sku", "reason"):
            if key in args:
                payload[key] = args[key]
        if name == "issue_refund":
            try:
                check = self.store.check_refund(
                    str(args.get("order_id", "")),
                    str(args.get("sku", "")),
                    str(args.get("reason", "")),
                )
            except Exception:
                check = {}
            if isinstance(check, dict) and "amount" in check:
                payload["amount"] = check["amount"]
        return payload

    def _log_model_error(self, thread_id: str, error: Exception) -> None:
        log_event(
            self.log_path,
            "error",
            level="ERROR",
            thread_id=thread_id,
            where="model",
            error=f"{type(error).__name__}: {error}",
        )
        log_event(
            self.log_path,
            "message_out",
            thread_id=thread_id,
            text=APOLOGY,
        )

    def _run(
        self,
        thread_id: str,
        payload: Any,
        config: dict[str, Any],
    ) -> dict[str, Any]:
        self._pending.pop(thread_id, None)
        seen_tool_ids: set[str] = set()
        try:
            reply, actions = collect_stream(
                self.agent,
                payload,
                config,
                lambda _line: None,
                seen_tool_ids,
            )
        except Exception as error:
            self._log_model_error(thread_id, error)
            return self._reply_response(thread_id, APOLOGY)
        if actions:
            self._pending[thread_id] = actions
            pending = [self._pending_payload(action) for action in actions]
            return self._pending_response(thread_id, pending)
        return self._reply_response(thread_id, reply)

    def list_pending_refunds(self) -> list[dict[str, Any]]:
        """Return a snapshot of refund requests waiting for staff decisions."""
        results: list[dict[str, Any]] = []
        for thread_id in list(self._pending.keys()):
            lock = self._lock_for(thread_id)
            with lock:
                actions = self._pending.get(thread_id)
                if not actions:
                    continue
                for action in actions:
                    pending = self._pending_payload(action)
                    pending["thread_id"] = thread_id
                    results.append(pending)
        return results

    def chat(self, thread_id: str, message: str) -> dict[str, Any]:
        """Run one customer message for a thread and return reply or pending refund."""
        lock = self._lock_for(thread_id)
        with lock:
            if self._pending.get(thread_id):
                raise ApprovalPendingError(
                    "A refund is waiting for staff approval in this chat."
                )
            config = {
                "configurable": {"thread_id": thread_id},
                "max_concurrency": 1,
            }
            payload: Any = {"messages": [HumanMessage(content=message)]}
            return self._run(thread_id, payload, config)

    def approve(
        self, thread_id: str, decision: str, reason: str | None = None
    ) -> dict[str, Any]:
        """Resume the waiting refund with the staff decision and continue chat."""
        normalized = normalize_decision(decision)
        lock = self._lock_for(thread_id)
        with lock:
            actions = self._pending.get(thread_id)
            if not actions:
                raise NoPendingApprovalError(
                    "There is no refund waiting for staff approval in this chat."
                )
            decision_payload = _decision_payload(normalized, reason)
            decisions = [dict(decision_payload) for _ in actions]
            config = {
                "configurable": {"thread_id": thread_id},
                "max_concurrency": 1,
            }
            payload: Any = Command(resume={"decisions": decisions})
            return self._run(thread_id, payload, config)
