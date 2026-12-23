"""Offline tests for visible safe streaming cadence."""

from __future__ import annotations

import inspect
from pathlib import Path

from copilot import api as api_module

ROOT = Path(__file__).resolve().parents[1]


def test_SC1_small_safe_fragments_reconstruct_exact_reply() -> None:
    text = "Refunds are paid within seven days after staff approve the request. Thanks for asking."
    chunks = api_module._reply_chunks(text)

    assert api_module.STREAM_CHUNK_CHARS <= 6
    assert len(chunks) >= 10
    assert all(chunks)
    assert "".join(chunks) == text


def test_SC2_async_stream_contract_and_headers_unchanged() -> None:
    api_source = (ROOT / "copilot" / "api.py").read_text(encoding="utf-8")

    assert inspect.isasyncgenfunction(api_module._stream_customer_chat)
    assert "asyncio.to_thread" in api_source
    assert ": keep-alive\\n\\n" in api_source
    assert "await asyncio.sleep(STREAM_CHUNK_DELAY_SECONDS)" in api_source
    assert '_sse_event("delta"' in api_source
    assert '_sse_event("done"' in api_source
    assert '"error"' in api_source
    assert '"Cache-Control": "no-cache, no-transform"' in api_source
    assert '"X-Accel-Buffering": "no"' in api_source
    assert '"Connection": "keep-alive"' in api_source
    assert 0.012 < api_module.STREAM_CHUNK_DELAY_SECONDS <= 0.03


def test_SC3_normal_pacing_stays_bounded() -> None:
    text = ("Please check my recent QuickBasket order and explain the refund policy. " * 4).strip()
    chunks = api_module._reply_chunks(text)
    total_seconds = max(0, len(chunks) - 1) * api_module.STREAM_CHUNK_DELAY_SECONDS

    assert len(text) >= 280
    assert "".join(chunks) == text
    assert len(chunks) >= 20
    assert total_seconds < 3.0
