"""Runtime path tests for Vercel's read-only deployment filesystem."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from copilot import config, store


class _FakeQdrantClient:
    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs


def test_configured_db_path_uses_tmp_on_vercel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setenv("DB_PATH", "db/quickbasket.db")
    assert store.configured_db_path() == "db/quickbasket.db"

    monkeypatch.setenv("VERCEL", "1")
    assert store.configured_db_path() == "/tmp/quickbasket.db"

    monkeypatch.setenv("DB_PATH", "/tmp/custom.db")
    assert store.configured_db_path() == "/tmp/custom.db"

    monkeypatch.setenv("DB_PATH", ":memory:")
    assert store.configured_db_path() == ":memory:"


def test_prepare_vercel_qdrant_path_copies_index_without_lock(
    tmp_path: Path,
) -> None:
    source = tmp_path / "qdrant_data"
    source.mkdir()
    (source / "meta.json").write_text("{}", encoding="utf-8")
    (source / ".lock").write_text("lock", encoding="utf-8")
    runtime_root = tmp_path / "runtime"

    result = config._prepare_vercel_qdrant_path(
        str(source), runtime_root=runtime_root
    )

    target = runtime_root / "qdrant_data"
    assert result == str(target)
    assert (target / "meta.json").read_text(encoding="utf-8") == "{}"
    assert not (target / ".lock").exists()


def test_get_vector_client_prepares_local_index_on_vercel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "QdrantClient", _FakeQdrantClient)
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_PATH", "qdrant_data")
    monkeypatch.setattr(
        config,
        "_prepare_vercel_qdrant_path",
        lambda path: "/tmp/qdrant_data",
    )

    client = config.get_vector_client()

    assert client.kwargs == {"path": "/tmp/qdrant_data"}
