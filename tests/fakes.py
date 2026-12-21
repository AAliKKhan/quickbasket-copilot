"""Fake chat model for tests. Never calls a real provider."""

from __future__ import annotations

from typing import Any, Sequence

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import Field
from qdrant_client import QdrantClient


def fake_embeddings() -> DeterministicFakeEmbedding:
    """Return deterministic 64-dimension embeddings for offline tests."""
    return DeterministicFakeEmbedding(size=64)


def memory_qdrant() -> QdrantClient:
    """Return an in-memory Qdrant client for offline tests."""
    return QdrantClient(":memory:")


class ScriptedChatModel(BaseChatModel):
    """Plays back scripted replies in order and records every call.

    Script items may be:
    - ``str`` or ``AIMessage``: a normal model reply.
    - ``Exception`` instance: raised when reached.
    - a pydantic model instance or ``dict``: returned by ``with_structured_output``.
    - a callable taking the messages and returning an ``AIMessage`` or structured value.
    """

    script: list[Any] = Field(default_factory=list)
    script_index: int = 0
    calls: list[list[BaseMessage]] = Field(default_factory=list)
    bound_tools: list[list[str]] = Field(default_factory=list)
    structured_calls: list[Any] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "scripted-fake"

    def _next(self, messages: list[BaseMessage], schema: Any = None) -> Any:
        if self.script_index >= len(self.script):
            raise AssertionError(
                f"ScriptedChatModel ran out of scripted replies (calls: {len(self.calls)})."
            )
        item = self.script[self.script_index]
        self.script_index += 1
        if isinstance(item, Exception):
            raise item
        if callable(item) and not isinstance(item, (AIMessage, BaseMessage)):
            item = item(messages)
        if schema is not None and isinstance(item, dict):
            return schema(**item)
        if schema is not None and not isinstance(item, schema):
            raise AssertionError(
                f"Script item {item!r} is not a {getattr(schema, '__name__', schema)}."
            )
        return item

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.calls.append(list(messages))
        item = self._next(list(messages))
        if isinstance(item, str):
            item = AIMessage(content=item)
        if not isinstance(item, AIMessage):
            raise AssertionError(f"Expected an AIMessage reply, got {item!r}.")
        return ChatResult(generations=[ChatGeneration(message=item)])

    def bind_tools(
        self,
        tools: Sequence[Any],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> "ScriptedChatModel":
        names: list[str] = []
        for tool in tools:
            if isinstance(tool, dict):
                name = tool.get("name") or tool.get("function", {}).get("name")
            else:
                name = getattr(tool, "name", None) or getattr(tool, "__name__", None)
            if name:
                names.append(str(name))
        self.bound_tools.append(names)
        return self

    def with_structured_output(
        self,
        schema: Any,
        *,
        method: str | None = None,
        **kwargs: Any,
    ) -> RunnableLambda:
        self.structured_calls.append(schema)

        def _invoke(input: Any) -> Any:
            messages = input if isinstance(input, list) else [input]
            value = self._next(list(messages), schema=schema)
            if schema is not None and isinstance(value, dict):
                return schema(**value)
            return value

        return RunnableLambda(_invoke)

    def last_tool_result(self, tool_name: str) -> BaseMessage:
        """Return the newest ToolMessage for tool_name from the recorded calls."""
        from langchain_core.messages import ToolMessage

        for call in reversed(self.calls):
            for message in reversed(call):
                if (
                    isinstance(message, ToolMessage)
                    and message.name == tool_name
                ):
                    return message
        raise AssertionError(f"No ToolMessage for {tool_name!r} was sent to the model.")
