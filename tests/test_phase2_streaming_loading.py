"""Offline tests for the Phase 2 streaming loading experience."""

from __future__ import annotations

from pathlib import Path

from copilot import api as api_module

ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT / "frontend"
TEMPLATES_DIR = ROOT / "templates"
FORBIDDEN_FRONTEND = (
    "innerHTML",
    "outerHTML",
    "insertAdjacentHTML",
    "document.write",
    "eval(",
    "new Function",
    "localStorage",
    "sessionStorage",
)


def read_frontend(name: str) -> str:
    return (FRONTEND_DIR / name).read_text(encoding="utf-8")


def test_SL1_loading_indicator_is_present_and_animated() -> None:
    html = (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")
    styles = read_frontend("styles.css")

    for marker in (
        'id="typing-status"',
        'id="typing-label"',
        'class="typing-dots"',
        'class="typing-dot"',
        'role="status"',
        'aria-live="polite"',
        'aria-hidden="true"',
        "typing...",
    ):
        assert marker in html, marker

    for marker in (
        ".typing-note",
        ".typing-dots",
        ".typing-dot",
        "@keyframes typing-dot",
        "animation:",
    ):
        assert marker in styles, marker


def test_SL2_frontend_hides_loading_on_first_delta_and_cleans_up() -> None:
    script = read_frontend("app.js")

    for marker in (
        "typingLabel",
        "typingDots",
        "showTypingStatus",
        "hideTypingStatus",
        "firstDelta",
        "hideTypingStatus();",
        "setSending(false)",
        "state.streamController",
        "finally",
    ):
        assert marker in script, marker


def test_SL3_streaming_is_visible_and_reconstructs_reply() -> None:
    text = "one two three four five six seven eight nine ten"
    chunks = api_module._reply_chunks(text)

    assert api_module.STREAM_CHUNK_CHARS <= 24
    assert 0.012 < api_module.STREAM_CHUNK_DELAY_SECONDS <= 0.03
    assert len(chunks) >= 3
    assert "".join(chunks) == text


def test_SL4_existing_safe_stream_contract_stays_intact() -> None:
    api_source = (ROOT / "copilot" / "api.py").read_text(encoding="utf-8")
    script = read_frontend("app.js")

    for marker in (
        "/api/chat/stream",
        "_execute_customer_chat",
        '_sse_event("delta"',
        '_sse_event("done"',
        "text/event-stream",
    ):
        assert marker in api_source, marker

    for marker in (
        'fetch("/api/chat/stream"',
        "TextDecoder",
        "getReader",
        "parseSseEvent",
        "consumeChatStream",
        "renderStreamDetails",
        '"delta"',
        '"done"',
        '"error"',
        "AbortController",
        "handleChatResponse",
        'fetch("/api/chat"',
    ):
        assert marker in script, marker


def test_SL5_reduced_motion_disables_dot_animation() -> None:
    styles = read_frontend("styles.css")
    reduced = styles[styles.index("@media (prefers-reduced-motion: reduce)") :]

    assert ".typing-dot" in reduced
    assert "animation: none" in reduced


def test_SL6_frontend_has_no_unsafe_rendering_or_storage() -> None:
    script = read_frontend("app.js")

    assert "textContent" in script
    for forbidden in FORBIDDEN_FRONTEND:
        assert forbidden not in script, forbidden
