"""Offline static tests for smooth client-side safe reply reveal."""

from __future__ import annotations

from pathlib import Path

from copilot import api as api_module

ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT / "frontend"
FORBIDDEN_FRONTEND = (
    "localStorage",
    "sessionStorage",
    "innerHTML",
    "outerHTML",
    "insertAdjacentHTML",
    "document.write",
    "eval(",
    "new Function",
)


def _script() -> str:
    return (FRONTEND_DIR / "app.js").read_text(encoding="utf-8")


def test_RV1_frontend_has_safe_paced_reveal_controls() -> None:
    script = _script()

    for marker in (
        "REVEAL_INTERVAL_MS",
        "REVEAL_CHARS_PER_TICK",
        "scheduleReveal",
        "revealedChars",
        "revealTimer",
        "setTimeout",
        "clearTimeout",
        "accumulated.slice(0, revealedChars)",
        "firstDelta",
        "hideTypingStatus();",
        "updateAssistantBubble",
        "ensureAssistantBubble",
        "textContent",
    ):
        assert marker in script, marker


def test_RV2_done_is_deferred_until_queue_drains() -> None:
    script = _script()

    for marker in (
        "pendingDone",
        "applyPendingDone",
        "waitForReveal",
        "function handleStreamEvent",
        "finished = true",
        "await waitForReveal();",
        "renderStreamDetails",
        "handleChatResponse(threadId, data)",
    ):
        assert marker in script, marker

    event_block = script[
        script.index("function handleStreamEvent") : script.index("try {\n      const response = await fetch(\"/api/chat/stream\"")
    ]
    done_block = event_block[
        event_block.index('if (eventName === "done"') : event_block.index(
            'if (eventName === "error")'
        )
    ]
    assert "pendingDone = data" in done_block
    assert "scheduleReveal()" in done_block
    assert "renderStreamDetails" not in done_block
    apply_block = script[
        script.index("function applyPendingDone") : script.index(
            "function scheduleReveal"
        )
    ]
    assert "applyPendingDone()" in script
    assert "renderStreamDetails" in apply_block
    assert "handleChatResponse(threadId, data)" in apply_block


def test_RV3_cleanup_guards_abort_new_chat_logout_and_errors() -> None:
    script = _script()

    for marker in (
        "cancelReveal",
        "function isCurrentStream()",
        "threadId !== state.threadId",
        "isSignedIn()",
        "AbortError",
        "cancelReveal();",
        "revealWaiter",
    ):
        assert marker in script, marker

    send_block = script[script.index("async function sendMessage") :]
    assert send_block.count("isCurrentStream()") >= 4
    assert "cancelReveal();" in send_block[send_block.index("} catch (error)") :]
    assert "signal: controller ? controller.signal : undefined" in send_block


def test_RV4_backend_stream_contract_is_unchanged() -> None:
    api_source = (ROOT / "copilot" / "api.py").read_text(encoding="utf-8")

    assert api_module.STREAM_CHUNK_CHARS == 5
    assert 0.012 < api_module.STREAM_CHUNK_DELAY_SECONDS <= 0.03
    for marker in (
        "async def _stream_customer_chat",
        ": keep-alive\\n\\n",
        '_sse_event("delta"',
        '_sse_event("done"',
        '"Cache-Control": "no-cache, no-transform"',
    ):
        assert marker in api_source, marker


def test_RV5_no_storage_or_unsafe_html_and_fallbacks_remain() -> None:
    script = _script()

    for forbidden in FORBIDDEN_FRONTEND:
        assert forbidden not in script, forbidden
    for marker in (
        'fetch("/api/chat"',
        "sendJsonChat",
        "handleChatResponse",
        "status === 404 || response.status === 405",
        "textContent",
    ):
        assert marker in script, marker
