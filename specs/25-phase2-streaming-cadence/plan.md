# Plan: Visible streaming cadence (Phase 2)

- Spec: specs/25-phase2-streaming-cadence/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Keep the existing async keep-alive stream, anti-buffering headers and 30 ms pause unchanged. Reduce `STREAM_CHUNK_CHARS` from 12 to 5 so `_reply_chunks` emits more small fragments at word boundaries. More fragments make the safe reply span a longer visible delivery window, producing multiple progressive updates through the production edge while keeping normal replies under a few seconds.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/api.py` | Changed | Reduces the safe reply fragment target. |
| `tests/test_phase2_streaming_cadence.py` | New | Offline tests for SC1-SC4. |
| `specs/25-phase2-streaming-cadence/*` | New | Spec, plan and task tracking. |

## 3. Data
- No API, cookie, history, payload or event shape changes.
- `delta` text fragments become smaller; joining them still equals the exact final validated reply.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `_reply_chunks(text)` | validated reply | more ordered safe fragments | SC1, SC3 |
| `_stream_customer_chat(...)` | validated reply | unchanged paced SSE stream | SC2 |

## 5. Screens
No visual changes. Existing chat rendering already appends each safe delta to one assistant bubble; smaller deltas simply grow the bubble more smoothly.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_SC1_small_safe_fragments_reconstruct_exact_reply` | SC1-a | `tests/test_phase2_streaming_cadence.py` |
| `test_SC2_async_stream_contract_and_headers_unchanged` | SC2-a | `tests/test_phase2_streaming_cadence.py` |
| `test_SC3_normal_pacing_stays_bounded` | SC3-a | `tests/test_phase2_streaming_cadence.py` |
| Full existing suite | SC4-a | `tests/` |

## 7. Risks
- Increasing fragment count adds at most a bounded delay; keep the pause unchanged so long replies do not become too slow.
- Existing tests require the pause above 12 ms and at or below 30 ms; do not change it.
- Streaming tests with short replies still need at least three chunks; smaller chunks only increase the count.
- Do not alter the SSE parser or UI; keep-alive comments remain ignored by the client.
