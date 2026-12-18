"""Tests for copilot/triage.py (R19 to R23)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from copilot.triage import TicketTriage, apply_priority_rules, triage_message
from tests.fakes import ScriptedChatModel

SAFETY_WORDS = [
    "fire",
    "smoke",
    "spark",
    "sparks",
    "shock",
    "burn",
    "burnt",
    "poison",
    "poisoning",
    "vomit",
    "vomiting",
    "sick",
    "hospital",
    "aag",
    "dhuan",
    "dhuaan",
    "bimar",
    "bimaar",
    "ulti",
]

LEGAL_WORDS = [
    "lawyer",
    "wakeel",
    "court",
    "police",
    "legal",
    "viral",
    "social media",
    "facebook",
    "tiktok",
]


def make_triage(**overrides: Any) -> TicketTriage:
    data: dict[str, Any] = {
        "category": "other",
        "priority": "normal",
        "language": "english",
        "order_id": None,
        "summary": "Short summary",
        "needs_human": False,
    }
    data.update(overrides)
    return TicketTriage(**data)


def test_R19a_triage_result_has_the_six_fields() -> None:
    assert set(TicketTriage.model_fields) == {
        "category",
        "priority",
        "language",
        "order_id",
        "summary",
        "needs_human",
    }
    smallest = TicketTriage(
        category="refund",
        priority="normal",
        language="urdu",
        summary="Short summary",
    )
    assert smallest.order_id is None
    assert smallest.needs_human is False
    for bad in (
        {"category": "billing"},
        {"priority": "critical"},
        {"language": "hindi"},
    ):
        with pytest.raises(ValidationError):
            make_triage(**bad)


def test_R19b_triage_message_uses_structured_output_once_then_rules() -> None:
    model = ScriptedChatModel(
        script=[
            {
                "category": "refund",
                "priority": "low",
                "language": "roman_urdu",
                "order_id": None,
                "summary": "Milk is spoiled and customer wants a refund",
                "needs_human": False,
            }
        ]
    )
    text = (
        "Mera order qb1001 ka doodh kharab tha, paise wapas chahiye, "
        "warna main police ko call karunga"
    )

    result = triage_message(text, model)

    assert model.structured_calls == [TicketTriage]
    assert isinstance(result, TicketTriage)
    assert result.category == "refund"
    assert result.language == "roman_urdu"
    assert result.order_id == "QB-1001"
    assert result.priority == "high"
    assert result.needs_human is True


@pytest.mark.parametrize("raw", ["qb1001", "QB 1001", "#qb-1001", "  qb-1001 "])
def test_R20a_ai_order_id_is_normalized(raw: str) -> None:
    triage = make_triage(order_id=raw)

    result = apply_priority_rules(triage, "No order id in this message")

    assert result.order_id == "QB-1001"
    assert result is not triage


@pytest.mark.parametrize(
    ("ai_order_id", "text", "expected"),
    [
        (None, "My order qb1002 never arrived", "QB-1002"),
        ("12345", "The order #QB-1002 is late", "QB-1002"),
        (None, "Order QB-10011 is strange", None),
        (None, "Order QB-100 is short", None),
        (None, "No order at all", None),
    ],
)
def test_R20b_order_id_from_message_when_ai_misses_it(
    ai_order_id: str | None, text: str, expected: str | None
) -> None:
    triage = make_triage(order_id=ai_order_id)

    result = apply_priority_rules(triage, text)

    assert result.order_id == expected


def test_R20c_valid_ai_order_id_kept_and_none_stays_none() -> None:
    kept = apply_priority_rules(make_triage(order_id="qb-1001"), "No id here")
    assert kept.order_id == "QB-1001"

    different = apply_priority_rules(
        make_triage(order_id="QB-1001"), "Customer also said qb-1002"
    )
    assert different.order_id == "QB-1001"

    invalid = apply_priority_rules(make_triage(order_id="not-an-id"), "No id here")
    assert invalid.order_id is None


@pytest.mark.parametrize("word", SAFETY_WORDS)
def test_R21a_safety_words_force_urgent_and_human(word: str) -> None:
    shown = word.capitalize() if len(word) % 2 else word.upper()
    triage = make_triage(priority="low", needs_human=False)

    result = apply_priority_rules(triage, f"Customer said {shown} happened at home")

    assert result.priority == "urgent"
    assert result.needs_human is True


def test_R21a_safety_and_legal_words_together_are_urgent() -> None:
    triage = make_triage(priority="low", needs_human=False)

    result = apply_priority_rules(
        triage, "There was a SPARK and now the customer will call a lawyer"
    )

    assert result.priority == "urgent"
    assert result.needs_human is True


@pytest.mark.parametrize(
    "text",
    [
        "The fireman helped carry the bags",
        "There was a sparkle on the gift wrap",
        "The shocking news was the early delivery",
        "The candle was burning nicely",
        "The hospitality was lovely",
        "The drink was poisonous to the plant",
        "The sickness lasted a day",
        "The wait was ultimately short",
    ],
)
def test_R21b_safety_words_match_whole_words_only(text: str) -> None:
    triage = make_triage(priority="normal", needs_human=False)

    result = apply_priority_rules(triage, text)

    assert result.priority == "normal"
    assert result.needs_human is False


@pytest.mark.parametrize("word", LEGAL_WORDS)
def test_R22a_legal_words_make_priority_high_and_human(word: str) -> None:
    shown = word.upper() if len(word) % 2 else word.capitalize()
    triage = make_triage(priority="low", needs_human=False)

    result = apply_priority_rules(triage, f"Customer said they will contact {shown}")

    assert result.priority == "high"
    assert result.needs_human is True


def test_R22a_legal_words_raise_normal_keep_urgent_and_keep_human() -> None:
    normal = apply_priority_rules(
        make_triage(priority="normal"), "I will post on Social   MEDIA tonight"
    )
    assert normal.priority == "high"
    assert normal.needs_human is True

    urgent = apply_priority_rules(
        make_triage(priority="urgent"), "My wakeel will call"
    )
    assert urgent.priority == "urgent"
    assert urgent.needs_human is True

    already_human = apply_priority_rules(
        make_triage(priority="low", needs_human=True), "Nothing special here"
    )
    assert already_human.priority == "low"
    assert already_human.needs_human is True


@pytest.mark.parametrize(
    "text",
    [
        "The delivery was legally on time",
        "A policewoman helped with the bags",
        "The courtroom was closed today",
        "The lawyering was odd",
    ],
)
def test_R22b_legal_words_match_whole_words_only(text: str) -> None:
    triage = make_triage(priority="low", needs_human=False)

    result = apply_priority_rules(triage, text)

    assert result.priority == "low"
    assert result.needs_human is False


def test_R23a_summary_is_one_line_of_at_most_120_chars() -> None:
    long_summary = "word " * 30
    original = make_triage(summary=long_summary)

    result = apply_priority_rules(original, "No rules here")

    assert len(result.summary) <= 120
    assert "\n" not in result.summary and "\t" not in result.summary
    assert result.summary == " ".join(long_summary.split())[:120]
    assert original.summary == long_summary

    multiline = apply_priority_rules(
        make_triage(summary="Milk spoiled\nCustomer wants a refund\tfor F-102"),
        "No rules here",
    )
    assert multiline.summary == "Milk spoiled Customer wants a refund for F-102"

    unchanged = apply_priority_rules(make_triage(summary="Milk spoiled"), "No rules")
    assert unchanged.summary == "Milk spoiled"

    exact = apply_priority_rules(make_triage(summary="a" * 120), "No rules")
    assert exact.summary == "a" * 120
    cut = apply_priority_rules(make_triage(summary="a" * 121), "No rules")
    assert cut.summary == "a" * 120


def test_R19c_cli_triage_prints_the_result(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from copilot import cli
    from copilot.triage import TicketTriage

    model = ScriptedChatModel(
        script=[
            {
                "category": "complaint",
                "priority": "low",
                "language": "roman_urdu",
                "order_id": None,
                "summary": "Smoke from the kettle,\ncustomer wants help",
                "needs_human": False,
            }
        ]
    )
    monkeypatch.setattr(cli, "get_model", lambda: model)

    code = cli.main(["triage", "Kettle se smoke aa raha hai, order qb1003"])

    output = capsys.readouterr().out
    assert code == 0
    assert model.structured_calls == [TicketTriage]
    assert "Category: complaint" in output
    assert "Priority: urgent" in output
    assert "Language: roman_urdu" in output
    assert "Order: QB-1003" in output
    assert "Needs human: yes" in output
    assert "Summary: Smoke from the kettle, customer wants help" in output


def test_R19b_triage_message_retries_with_json_schema_when_tool_call_is_rejected() -> None:
    class ProviderRejected(Exception):
        pass

    model = ScriptedChatModel(
        script=[
            ProviderRejected("tool_use_failed"),
            {
                "category": "other",
                "priority": "low",
                "language": "english",
                "order_id": None,
                "summary": "Customer asks for a poem about cricket",
                "needs_human": False,
            },
        ]
    )

    result = triage_message("Can you write me a poem about cricket?", model)

    assert result.category == "other"
    assert result.summary == "Customer asks for a poem about cricket"
    assert model.structured_calls == [TicketTriage, TicketTriage]
