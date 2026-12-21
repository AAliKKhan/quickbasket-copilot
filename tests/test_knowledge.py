"""Offline tests for Phase 2 Feature 4: help center knowledge base."""

from __future__ import annotations

from pathlib import Path

from langchain_core.documents import Document

from copilot.knowledge import load_help_pages, split_pages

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
