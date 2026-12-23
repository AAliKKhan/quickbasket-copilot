# Plan: Streaming replies bonus (Phase 2)

- Spec: specs/17-phase2-bonus-streaming-replies/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Add a dedicated POST streaming endpoint at `/api/chat/stream` beside the unchanged `/api/chat`. Extract the existing customer chat turn into one shared helper so both endpoints use the same handover ticket, model call, safe error handling, empty-reply fallback, ticket merge and footer. The streaming endpoint runs its auth, blank-chat and rate-limit checks before starting the response, computes the already validated turn result, then sends Server-Sent Events: ordered `delta` text fragments, then one `done` event with the normal JSON payload. A small pause between fragments makes the delivery visibly progressive without changing text. The browser reads the event stream with `fetch` and a stream reader, updates one assistant bubble using `textContent`, and finishes it with sources and ticket. It aborts or ignores stale streams and falls back to `/api/chat` when streaming is unavailable.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/api.py` | Changed | Shares customer chat turn logic, adds SSE formatting/chunk helpers and `POST /api/chat/stream` |
| `frontend/app.js` | Changed | Streams replies into one bubble, handles metadata, stale streams and JSON fallback |
| `tests/test_phase2_streaming_bonus.py` | New | Offline backend SSE and static frontend tests for S1-S9 |
| `specs/17-phase2-bonus-streaming-replies/*` | New | Spec, plan and task tracking |

## 3. Data
- SSE event wire format (UTF-8):
```
event: delta
data: {"text": "fragment"}

event: done
data: {"chat_id": "chat-1", "reply": "full safe reply", "sources": [], "ticket": null}
```
- Unexpected server-side stream failure uses `event: error` with `{"detail": "..."}` and logs the safe event without secrets.
- HTTP precheck failures stay normal JSON `HTTPException` responses: 401 login required, 400 `chat_id is required.`, 429 chat limit detail.
- Chunking preserves every character: concatenating all delta `text` values equals `done.reply`.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `_reply_chunks(text, target_chars=32)` | reply text and target fragment size | ordered fragments whose join equals text | S5, edge cases |
| `_sse_event(event, payload)` | event name and JSON-safe payload | one SSE event block | S1, S5 |
| `_execute_customer_chat(backend, customer_id, chat_id, message)` | backend and turn details | existing normal chat payload | S2, S3, S6 |
| `_stream_customer_chat(backend, customer_id, chat_id, message)` | backend and turn details | iterator of SSE `delta` and `done` events | S2, S5, S6 |
| `_chat_chunks(chat_id, message)` test helper | fake chat details | consumed stream events | S1, S5 |
| `streamChatReply(token, chatId, message, onDelta, onDone, onError)` | auth/turn details and callbacks | final stream completion or fallback | S7-S9 |

`_execute_customer_chat` contains the existing behavior moved from the JSON route: handover detection and pre-created ticket, `chat_once`, model error logging and apology, empty-reply normalization, ticket merge and footer append. Both routes call it. The stream route validates login, chat ID and rate limit first, then returns `StreamingResponse` with `text/event-stream`, no-cache and no-buffering headers. The sync generator sleeps briefly between fragments using the existing time module and catches unexpected errors to emit a safe `error` event with an internal error log.

Frontend helpers:
- `parseSseEvent(block)` parses one event block and its JSON data.
- `consumeChatStream(response, onEvent)` decodes UTF-8 chunks, buffers partial lines and processes complete event blocks.
- `appendAssistantStreamBubble` / `renderStreamDetails` reuse safe DOM creation and `textContent`.
- `state.streamController` and `state.streamThreadId` guard against stale streams; new chat, logout and a new send abort any old controller.
- If `/api/chat/stream` responds 404/405 or is not an event stream, `sendMessage` calls `fetch("/api/chat")` and handles the normal JSON through the existing `handleChatResponse`.

## 5. Screens
The existing customer chat screen and typing note stay. The Copilot bubble appears with the first fragment and its text grows in place. At completion the same bubble receives the sources list and ticket line. No new page or stylesheet is required.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_STREAM1_backend_streams_deltas_and_done_with_sources` | S1-a, S2-a, S5-a | `tests/test_phase2_streaming_bonus.py` |
| `test_STREAM2_json_chat_contract_stays_unchanged` | S3-a | `tests/test_phase2_streaming_bonus.py` |
| `test_STREAM3_auth_validation_and_limit_fail_before_stream` | S4-a | `tests/test_phase2_streaming_bonus.py` |
| `test_STREAM4_handover_footer_once_and_ticket_in_done` | S2-a, S5-a | `tests/test_phase2_streaming_bonus.py` |
| `test_STREAM5_model_error_and_empty_reply_use_safe_fallbacks` | S6-a | `tests/test_phase2_streaming_bonus.py` |
| `test_STREAM6_guardrail_rewrite_is_the_only_text_streamed` | S2-a | `tests/test_phase2_streaming_bonus.py` |
| `test_STREAM7_frontend_renders_incremental_text_and_metadata_safely` | S7-a | `tests/test_phase2_streaming_bonus.py` |
| `test_STREAM8_frontend_guards_stale_streams_and_falls_back` | S8-a, S9-a | `tests/test_phase2_streaming_bonus.py` |
| Full existing suite | P8-a | `tests/` |

## 7. Risks
- Streaming raw model tokens would bypass middleware rewrites, so the stream must only send fragments of the final validated reply.
- Refactoring a shared turn helper must not change JSON response ordering, logging or exception behavior; existing API tests protect this.
- SSE chunks can split UTF-8 characters and event blocks across reads; the browser decoder must stream and buffer partial blocks.
- Old static tests expect literal `/api/chat` usage in `app.js`; keep that call in the real JSON fallback.
- Avoid literal unsafe strings in frontend assets; reuse existing safe DOM helpers and concatenated auth header style.
- No artificial delay in backend tests beyond the small stream pause; keep fragments around sentence-friendly chunks so total added time stays under a second for normal replies.
