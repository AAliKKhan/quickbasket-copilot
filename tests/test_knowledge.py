"""Offline tests for Phase 2 Feature 4: help center knowledge base."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from langchain_core.documents import Document
from qdrant_client import QdrantClient

from copilot import cli
from copilot.knowledge import HelpSearch, build_index, load_help_pages, split_pages
from tests.fakes import fake_embeddings, memory_qdrant

ROOT = Path(__file__).resolve().parents[1]
HELP_DIR = ROOT / "data" / "help"


def test_K1_load_help_pages_reads_all_twenty_pages_with_metadata() -> None:
    pages = load_help_pages(HELP_DIR)
    assert len(pages) == 20
    assert all(isinstance(page, Document) for page in pages)
    assert [page.metadata["file"] for page in pages] == sorted(
        page.metadata["file"] for page in pages
    )
    for page in pages:
        assert page.metadata["file"].endswith(".md")
        assert page.metadata["title"]
        assert not page.metadata["title"].startswith("#")
        assert page.page_content.lstrip().startswith("# ")
    refund = next(
        page for page in pages if page.metadata["file"] == "07-refund-policy.md"
    )
    assert refund.metadata["title"] == "Refund policy"
    assert "Only delivered orders can get a refund" in refund.page_content


def test_K2_split_pages_records_heading_and_source() -> None:
    chunks = split_pages(load_help_pages(HELP_DIR))
    by_source = {chunk.metadata["source"]: chunk for chunk in chunks}
    source = "Refund policy › Who can get a refund"
    assert source in by_source
    chunk = by_source[source]
    assert chunk.metadata["file"] == "07-refund-policy.md"
    assert chunk.metadata["title"] == "Refund policy"
    assert chunk.metadata["heading"] == "Who can get a refund"
    assert "\u203a" in source
    assert "Only delivered orders can get a refund" in chunk.page_content


def test_K2_single_section_page_still_produces_a_titled_chunk() -> None:
    page = Document(
        page_content="# Solo page\n\n## Only section\nSome helpful body.",
        metadata={"file": "solo.md", "title": "Solo page"},
    )
    chunks = split_pages([page])
    assert len(chunks) == 1
    assert chunks[0].metadata["source"] == "Solo page › Only section"
    assert "Some helpful body." in chunks[0].page_content


def test_K2_long_section_is_split_to_max_size_with_overlap() -> None:
    body = " ".join(f"word{index}" for index in range(400))
    page = Document(
        page_content=f"# Long page\n\n## Long section\n{body}",
        metadata={"file": "long.md", "title": "Long page"},
    )
    chunks = split_pages([page], max_chars=200)
    assert len(chunks) >= 2
    assert all(len(chunk.page_content) <= 200 for chunk in chunks)
    assert all(chunk.metadata["heading"] == "Long section" for chunk in chunks)
    assert all(chunk.metadata["source"] == "Long page › Long section" for chunk in chunks)
    assert chunks[0].page_content[-30:] in chunks[1].page_content
    assert "word0" in chunks[0].page_content
    assert "word399" in chunks[-1].page_content


def test_K2_chunks_never_exceed_800_chars_for_given_help() -> None:
    pages = load_help_pages(HELP_DIR)
    chunks = split_pages(pages)
    assert len(chunks) > len(pages)
    assert all(len(chunk.page_content) <= 800 for chunk in chunks)
    assert {chunk.metadata["file"] for chunk in chunks} == {
        page.metadata["file"] for page in pages
    }
    assert all(chunk.metadata["source"].count("\u203a") == 1 for chunk in chunks)


def test_K3_K4_build_index_creates_collection_with_embedding_size() -> None:
    client = memory_qdrant()
    result = build_index(
        client,
        fake_embeddings(),
        collection="test_help",
        folder=HELP_DIR,
    )
    assert result["pages"] == 20
    assert result["chunks"] > 20
    assert client.collection_exists("test_help")
    collection = client.get_collection("test_help")
    assert collection.config.params.vectors.size == 64


def test_K5_build_index_returns_pages_and_chunks_and_stores_all() -> None:
    client = memory_qdrant()
    chunks = split_pages(load_help_pages(HELP_DIR))
    result = build_index(
        client,
        fake_embeddings(),
        collection="test_help",
        folder=HELP_DIR,
    )
    assert result == {"pages": 20, "chunks": len(chunks)}
    assert client.count("test_help").count == len(chunks)


def test_K5_rebuild_twice_has_same_counts_and_no_duplicates() -> None:
    client = memory_qdrant()
    embeddings = fake_embeddings()
    first = build_index(
        client, embeddings, collection="test_help", folder=HELP_DIR
    )
    second = build_index(
        client, embeddings, collection="test_help", folder=HELP_DIR
    )
    assert first == second
    assert client.count("test_help").count == second["chunks"]


def test_K5_rebuild_local_qdrant_has_no_duplicates(tmp_path: Path) -> None:
    client = QdrantClient(path=str(tmp_path / "qdrant"))
    try:
        embeddings = fake_embeddings()
        first = build_index(
            client, embeddings, collection="local_help", folder=HELP_DIR
        )
        second = build_index(
            client, embeddings, collection="local_help", folder=HELP_DIR
        )
        assert first == second
        assert client.count("local_help").count == second["chunks"]
    finally:
        client.close()


def _search_target() -> Document:
    chunks = split_pages(load_help_pages(HELP_DIR))
    return next(
        chunk
        for chunk in chunks
        if chunk.metadata["source"] == "Refund policy \u203a Who can get a refund"
    )


def test_K6_search_returns_at_most_three_best_first_with_source_and_score() -> None:
    client = memory_qdrant()
    embeddings = fake_embeddings()
    build_index(client, embeddings, collection="test_help", folder=HELP_DIR)
    search = HelpSearch(
        client, embeddings, collection="test_help", min_score=0.6
    )
    target = _search_target()
    answer = search.search(target.page_content)
    assert answer["found"] is True
    assert answer["error"] is None
    results = answer["results"]
    assert 1 <= len(results) <= 3
    assert results[0]["source"] == target.metadata["source"]
    assert results[0]["file"] == target.metadata["file"]
    assert results[0]["text"] == target.page_content
    assert results[0]["score"] > 0.99
    scores = [result["score"] for result in results]
    assert scores == sorted(scores, reverse=True)


def test_K7_search_below_cutoff_reports_not_found() -> None:
    client = memory_qdrant()
    embeddings = fake_embeddings()
    build_index(client, embeddings, collection="test_help", folder=HELP_DIR)
    answer = HelpSearch(
        client, embeddings, collection="test_help", min_score=0.99
    ).search("zzzz unrelated question zzzz")
    assert answer == {"found": False, "results": [], "error": None}


def test_K7_empty_query_is_not_found_without_error() -> None:
    answer = HelpSearch(
        memory_qdrant(),
        fake_embeddings(),
        collection="test_help",
        min_score=0.6,
    ).search("   ")
    assert answer == {"found": False, "results": [], "error": None}


def test_K7_score_equal_to_cutoff_counts_as_found() -> None:
    client = memory_qdrant()
    embeddings = fake_embeddings()
    build_index(client, embeddings, collection="test_help", folder=HELP_DIR)
    target = _search_target()
    answer = HelpSearch(
        client, embeddings, collection="test_help", min_score=1.0
    ).search(target.page_content)
    assert answer["found"] is True
    assert answer["error"] is None


def test_K8_search_missing_collection_returns_error() -> None:
    answer = HelpSearch(
        memory_qdrant(),
        fake_embeddings(),
        collection="missing_collection",
        min_score=0.6,
    ).search("refund")
    assert answer["found"] is False
    assert answer["results"] == []
    assert answer["error"]


class _BrokenClient:
    def get_collection(self, *args: object, **kwargs: object) -> None:
        raise RuntimeError("qdrant is down")


def test_K8_search_failure_returns_clear_error_without_crash() -> None:
    answer = HelpSearch(
        _BrokenClient(),  # type: ignore[arg-type]
        fake_embeddings(),
        collection="test_help",
        min_score=0.6,
    ).search("refund")
    assert answer["found"] is False
    assert answer["results"] == []
    assert "Help center" in answer["error"]
    assert "qdrant is down" in answer["error"]


class _CliFakeClient:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


def test_cli_rebuild_index_prints_pages_and_chunks(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    client = _CliFakeClient()
    calls: list[tuple[Any, Any, str]] = []

    def fake_build(
        client_arg: Any, embeddings_arg: Any, collection: str = "quickbasket_help"
    ) -> dict[str, int]:
        calls.append((client_arg, embeddings_arg, collection))
        return {"pages": 20, "chunks": 57}

    monkeypatch.setenv("QDRANT_COLLECTION", "custom_help")
    monkeypatch.setattr(cli, "get_embeddings", lambda: "fake-embeddings")
    monkeypatch.setattr(cli, "get_vector_client", lambda: client)
    monkeypatch.setattr(cli, "build_index", fake_build)
    assert cli.main(["rebuild-index"]) == 0
    assert calls == [(client, "fake-embeddings", "custom_help")]
    output = capsys.readouterr().out
    assert "20 pages" in output
    assert "57 chunks" in output
    assert client.closed is True


def test_cli_rebuild_index_reports_setup_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail() -> Any:
        raise RuntimeError("GOOGLE_API_KEY is missing.")

    monkeypatch.setattr(cli, "get_embeddings", fail)
    assert cli.main(["rebuild-index"]) == 1
    assert "GOOGLE_API_KEY is missing." in capsys.readouterr().out
