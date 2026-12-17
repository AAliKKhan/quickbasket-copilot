"""Tests for setup: config, store_today and the fake model."""

from __future__ import annotations

import pytest

from copilot import config
from tests.fakes import ScriptedChatModel


def test_store_today_reads_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STORE_TODAY", "2026-12-21")
    assert config.store_today() == "2026-12-21"


def test_store_today_missing_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STORE_TODAY", "   ")
    with pytest.raises(RuntimeError, match="STORE_TODAY"):
        config.store_today()


def test_get_model_missing_model_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODEL", "")
    with pytest.raises(RuntimeError, match="MODEL is missing"):
        config.get_model()


def test_get_model_missing_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODEL", "groq:llama-3.3-70b-versatile")
    monkeypatch.setenv("GROQ_API_KEY", "   ")
    with pytest.raises(RuntimeError, match="GROQ_API_KEY is missing"):
        config.get_model()


def test_get_model_google_missing_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-flash-lite")
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    with pytest.raises(RuntimeError, match="GOOGLE_API_KEY is missing"):
        config.get_model()


def test_get_model_bad_model_string_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODEL", "just-a-name")
    with pytest.raises(RuntimeError, match="provider:model-name"):
        config.get_model()


def test_get_model_builds_groq_with_retries_and_rate_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MODEL", "groq:llama-3.3-70b-versatile")
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")
    model = config.get_model()
    assert model.model_name == "llama-3.3-70b-versatile"
    assert model.rate_limiter is not None
    assert model.rate_limiter.requests_per_second == pytest.approx(0.1)
    assert model.max_retries == config.MAX_RETRIES


def test_get_model_builds_google_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-flash-lite")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")
    model = config.get_model()
    assert model.model == "gemini-3.1-flash-lite"
    assert model.rate_limiter is not None
    assert model.max_retries == config.MAX_RETRIES


def test_fake_model_records_messages_and_replays_script() -> None:
    fake = ScriptedChatModel(script=["hello", "world"])
    assert fake.invoke("first").content == "hello"
    assert fake.invoke("second").content == "world"
    assert len(fake.calls) == 2
    with pytest.raises(AssertionError, match="ran out"):
        fake.invoke("third")


def test_fake_model_bind_tools_records_names() -> None:
    def lookup_order(order_id: str) -> str:
        """Look up an order."""
        return order_id

    fake = ScriptedChatModel(script=["done"])
    bound = fake.bind_tools([lookup_order])
    assert bound is fake
    assert fake.bound_tools == [["lookup_order"]]
