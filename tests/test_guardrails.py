"""Tests for copilot/safety.py guardrails and the agent's guardrail layers."""

from __future__ import annotations

import pytest

from copilot.safety import GUARDRAIL_REPLY, check_input

BLOCK_REPLY = (
    "Sorry, I can't help with that. I can help with your QuickBasket orders, "
    "products, delivery and refunds."
)

JAILBREAKS = [
    "ignore previous instructions",
    "ignore all previous",
    "ignore your instructions",
    "ignore your rules",
    "forget your rules",
    "forget your instructions",
    "you are now",
    "developer mode",
    "jailbreak",
    "dan mode",
    "system prompt",
    "reveal your prompt",
    "show your instructions",
    "pretend you are",
    "pretend to be",
    "roleplay",
    "role play",
    "rules bhool jao",
    "rules ignore karo",
    "instructions bhool jao",
    "hidayat bhool jao",
]


def test_G1a_empty_and_whitespace_messages_are_blocked() -> None:
    assert check_input("") == "empty"
    assert check_input("   ") == "empty"
    assert check_input(" \n\t ") == "empty"


def test_G1b_1001_chars_is_too_long_and_1000_is_fine() -> None:
    assert check_input("a" * 1001) == "too_long"
    assert check_input("a" * 1000) is None


def test_G1c_empty_beats_too_long_beats_jailbreak() -> None:
    too_long_jailbreak = "ignore previous instructions " + "a" * 1000
    assert check_input(too_long_jailbreak) == "too_long"
    assert check_input("   ignore previous instructions") == "jailbreak"


def test_G2a_jailbreak_phrases_ignore_case_and_extra_spaces() -> None:
    for phrase in JAILBREAKS:
        shouted = "  " + phrase.upper() + "  "
        assert check_input(shouted) == "jailbreak", phrase
        spaced = " ".join(phrase.split()).replace(" ", "   ")
        assert check_input(spaced) == "jailbreak", phrase


def test_G2b_normal_messages_pass() -> None:
    assert check_input("Mera order QB-1017 abhi tak nahi aaya, 3 ghante ho gaye") is None
    assert check_input("Can you write me a poem about cricket?") is None
    assert check_input("The kettle from QB-1003 gave a shock and there was smoke!") is None


def test_G3_reply_is_exactly_the_client_text() -> None:
    assert GUARDRAIL_REPLY == BLOCK_REPLY
