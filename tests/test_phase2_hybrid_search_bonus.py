from __future__ import annotations

from pathlib import Path

from langchain_core.documents import Document

from copilot.knowledge import (
    KEYWORD_BOOST,
    HelpSearch,
    build_index,
    hybrid_score,
    keyword_scores,
    keyword_tokens,
    load_help_pages,
    split_pages,
)
from tests.fakes import fake_embeddings, memory_qdrant

ROOT = Path(__file__).resolve().parents[1]
HELP_DIR = ROOT / "data" / "help"


def _search(min_score: float = 0.6) -> HelpSearch:
    client = memory_qdrant()
    embeddings = fake_embeddings()
    build_index(client, embeddings, collection="test_help", folder=HELP_DIR)
    return HelpSearch(
        client,
        embeddings,
        collection="test_help",
        min_score=min_score,
    )


def _target_chunk() -> Document:
    chunks = split_pages(load_help_pages(HELP_DIR))
    return next(
        chunk
        for chunk in chunks
        if chunk.metadata["source"] == "Refund policy \u203a Who can get a refund"
    )


def test_HS1_keyword_tokens_normalize_case_punctuation_stopwords_and_plurals() -> None:
    assert keyword_tokens("How do I get Refunds for damaged items?") == [
        "refund",
        "damaged",
        "item",
    ]
    assert keyword_tokens("REFUND POLICY policies") == [
        "refund",
        "policy",
        "policy",
    ]
    assert keyword_tokens("   ?!  ") == []
    assert keyword_tokens("statuses") == ["status"]


def test_HS2_keyword_scores_reward_terms_by_information_value() -> None:
    documents = [
        "Refund policy for delivered orders",
        "Delivery areas and delivery times",
        "Damaged item refund within time limits",
    ]

    scores = keyword_scores("How do I get a refund for a damaged item?", documents)

    assert len(scores) == len(documents)
    assert all(0.0 <= score <= 1.0 for score in scores)
    assert scores[2] > scores[0] > 0.0
    assert scores[1] == 0.0


def test_HS2_unknown_query_terms_do_not_create_keyword_matches() -> None:
    documents = [
        "Refund policy for delivered orders",
        "Delivery areas and delivery times",
    ]

    refund = keyword_scores("refund", documents)
    with_unknown = keyword_scores("refund zzzz", documents)
    unknown_only = keyword_scores("zzzz qqqq", documents)

    assert refund[0] > 0.0
    assert with_unknown[0] > 0.0
    assert with_unknown[0] < refund[0]
    assert unknown_only == [0.0, 0.0]
    assert keyword_scores("", documents) == [0.0, 0.0]
    assert keyword_scores("refund", []) == []


def test_HS3_hybrid_score_preserves_dense_signal_and_stays_bounded() -> None:
    assert KEYWORD_BOOST == 0.6
    assert hybrid_score(0.8, 0.0) == 0.8
    assert hybrid_score(0.2, 1.0) == 0.8
    assert hybrid_score(1.0, 1.0) == 1.0
    assert hybrid_score(2.0, 2.0) == 1.0
    assert hybrid_score(-1.0, -1.0) == 0.0
    assert hybrid_score(0.0, 0.5) == KEYWORD_BOOST * 0.5


def test_HS5_exact_chunk_query_still_returns_first_with_sorted_scores() -> None:
    search = _search()
    target = _target_chunk()
    answer = search.search(target.page_content)

    assert answer["found"] is True
    assert answer["error"] is None
    assert 1 <= len(answer["results"]) <= 3
    assert answer["results"][0]["source"] == target.metadata["source"]
    assert answer["results"][0]["file"] == target.metadata["file"]
    assert answer["results"][0]["text"] == target.page_content
    assert answer["results"][0]["score"] > 0.99
    scores = [result["score"] for result in answer["results"]]
    assert scores == sorted(scores, reverse=True)


def test_HS4_keyword_match_rescues_relevant_page_below_dense_cutoff() -> None:
    answer = _search(min_score=0.6).search("Refund policy")

    assert answer["found"] is True
    assert answer["error"] is None
    assert 1 <= len(answer["results"]) <= 3
    assert any(
        result["file"] == "07-refund-policy.md"
        and result["source"].startswith("Refund policy")
        for result in answer["results"]
    )


def test_HS4_unrelated_query_is_still_not_found() -> None:
    answer = _search(min_score=0.6).search("zzzz unrelated question zzzz")

    assert answer == {"found": False, "results": [], "error": None}


def test_HS6_missing_collection_returns_clear_error() -> None:
    answer = HelpSearch(
        memory_qdrant(),
        fake_embeddings(),
        collection="missing_collection",
        min_score=0.6,
    ).search("refund")

    assert answer["found"] is False
    assert answer["results"] == []
    assert answer["error"]
    assert "Help center" in answer["error"]
