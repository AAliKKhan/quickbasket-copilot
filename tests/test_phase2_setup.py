"""Offline setup tests for Phase 2 Feature 4."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

import pytest
from qdrant_client import QdrantClient

from copilot import config
from tests.fakes import fake_embeddings, memory_qdrant

ROOT = Path(__file__).resolve().parents[1]


def test_P1_no_langchain_community_dependency() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    dependencies = [
        item.split(">", 1)[0].split("=", 1)[0].strip().lower()
        for item in project["project"]["dependencies"]
    ]
    assert "langchain-community" not in dependencies
    for required in (
        "langchain-qdrant",
        "langchain-text-splitters",
        "fastapi",
        "uvicorn",
    ):
        assert required in dependencies, required
    dev = [
        item.split(">", 1)[0].split("=", 1)[0].strip().lower()
        for item in project["dependency-groups"]["dev"]
    ]
    assert "httpx" in dev


def test_P2_env_example_has_phase2_settings_and_phase1_settings() -> None:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    for key in (
        "GOOGLE_API_KEY",
        "MODEL",
        "STORE_TODAY",
        "REQUESTS_PER_MINUTE",
        "STAFF_ACCOUNTS",
        "SESSION_SECRET",
        "EMBEDDING_MODEL",
        "EMBEDDING_DIM",
        "QDRANT_URL",
        "QDRANT_API_KEY",
        "QDRANT_PATH",
        "QDRANT_COLLECTION",
        "MIN_SCORE",
        "DB_PATH",
        "FRONTEND_ORIGIN",
        "MAX_MESSAGES_PER_10_MIN",
    ):
        assert f"{key}=" in text, key


def test_P2_given_help_customers_and_phase2_evals_are_copied() -> None:
    assert len(list((ROOT / "data" / "help").glob("*.md"))) == 20
    assert (ROOT / "data" / "customers.json").is_file()
    for name in (
        "help_cases.jsonl",
        "handover_cases.jsonl",
        "attacks_phase2.jsonl",
    ):
        assert (ROOT / "evals" / name).is_file(), name


def test_P3_get_embeddings_builds_google_embeddings_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("EMBEDDING_MODEL", "gemini-embedding-001")
    monkeypatch.setenv("EMBEDDING_DIM", "768")
    embeddings = config.get_embeddings()
    assert embeddings.model == "gemini-embedding-001"
    assert embeddings.output_dimensionality == 768
    assert embeddings.task_type is None


def test_P3_get_embeddings_missing_key_or_bad_dim_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setenv("EMBEDDING_MODEL", "gemini-embedding-001")
    monkeypatch.setenv("EMBEDDING_DIM", "768")
    with pytest.raises(RuntimeError, match="GOOGLE_API_KEY"):
        config.get_embeddings()

    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("EMBEDDING_DIM", "not-a-number")
    with pytest.raises(RuntimeError, match="EMBEDDING_DIM"):
        config.get_embeddings()


class _FakeQdrantClient:
    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs


def test_P3_get_vector_client_cloud_or_local_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "QdrantClient", _FakeQdrantClient)
    monkeypatch.setenv("QDRANT_URL", "https://example.cloud.qdrant.io:6333")
    monkeypatch.setenv("QDRANT_API_KEY", "qdrant-secret")
    monkeypatch.setenv("QDRANT_PATH", "unused-local")
    cloud = config.get_vector_client()
    assert cloud.kwargs == {
        "url": "https://example.cloud.qdrant.io:6333",
        "api_key": "qdrant-secret",
    }

    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_PATH", "custom/qdrant")
    local = config.get_vector_client()
    assert local.kwargs == {"path": "custom/qdrant"}


class _FakeEmbeddingsForRagCheck:
    def embed_query(self, text: str) -> list[float]:
        return [0.1, 0.2, 0.3, 0.4]


class _FakeClientForRagCheck:
    def get_collections(self) -> list[Any]:
        return []


def test_P3_rag_check_prints_length_and_qdrant_ok(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        config, "get_embeddings", lambda: _FakeEmbeddingsForRagCheck()
    )
    monkeypatch.setattr(config, "get_vector_client", lambda: _FakeClientForRagCheck())
    assert config.rag_check() == 0
    output = capsys.readouterr().out
    assert "4" in output
    assert "Qdrant OK" in output


def test_P4_fake_embeddings_are_deterministic_and_64_dimensional() -> None:
    embeddings = fake_embeddings()
    first = embeddings.embed_query("QuickBasket refund policy")
    second = embeddings.embed_query("QuickBasket refund policy")
    other = embeddings.embed_query("Delivery areas in Karachi")
    assert len(first) == 64
    assert first == second
    assert first != other


def test_P4_memory_qdrant_is_in_memory() -> None:
    client = memory_qdrant()
    assert isinstance(client, QdrantClient)
    assert client._client is not None


def test_P5_gitignore_ignores_db_and_qdrant_data() -> None:
    lines = [
        line.strip()
        for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    ]
    assert "db/" in lines
    assert "qdrant_data/" in lines
