# Plan: Smooth customer reply reveal (Phase 2)

- Spec: specs/26-phase2-smooth-reply-reveal/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Keep the server async SSE stream exactly as it is. In the customer send flow, queue validated `delta` text and reveal it over small timed steps using `setTimeout` and safe `textContent` updates to one assistant bubble. Hide the loading indicator on the first delta. Defer applying the `done` payload's final text, sources and ticket details until the reveal queue is empty; then apply exactly the existing done behavior. Stop and resolve all timers on errors, abort, new chat, logout or thread changes.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `frontend/app.js` | Changed | Adds paced safe text reveal queue and cleanup around existing stream handling. |
| `tests/test_phase2_smooth_reply_reveal.py` | New | Offline tests for RV1-RV6. |
| `specs/26-phase2-smooth-reply-reveal/*` | New | Spec, plan and task tracking. |

## 3. Data
- No API, cookie, storage or event-shape changes.
- Reveal constants: small tick interval around 24 ms and a few characters per tick, matching the server pace.
- Existing `delta`, `done` and `error` payloads remain unchanged.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `scheduleReveal()` | queued safe delta text and completion state | timed safe bubble updates | RV1, RV2 |
| `applyPendingDone()` | stored done payload | final reply, sources and ticket once | RV2, RV3 |
| `waitForReveal()` | none | resolves when reveal queue drains | RV2 |
| `cancelReveal()` | none | stops timers and resolves waiters | RV3 |
| `sendMessage(message)` | customer message | streams and smoothly reveals safe reply | RV1-RV5 |

Frontend details:
- Keep `accumulated`, `firstDelta`, `updateAssistantBubble`, `renderStreamDetails`, `handleStreamEvent`, `handleChatResponse` and existing fallback paths.
- On first non-empty delta, hide typing immediately and reveal the first few characters.
- On further deltas, only queue text; a timer reveals up to a few characters per tick from the accumulated validated text.
- On `done`, store the payload in `pendingDone`; apply the pending approval, final reply, sources, ticket and ticket refresh after the queue drains.
- Wait for reveal completion before the send function finishes, so the send button remains disabled until the bubble has finished growing.
- In catch/finally, cancel any timer and resolve waiters; `isCurrentStream()` guards every timer tick and completion apply.
- Keep fallback non-streaming JSON handling unchanged.

## 5. Screens
No layout changes. The assistant bubble grows smoothly from the first validated characters, then shows sources and ticket details when complete. The loading indicator still hides on the first safe fragment.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_RV1_frontend_has_safe_paced_reveal_controls` | RV1-a | `tests/test_phase2_smooth_reply_reveal.py` |
| `test_RV2_done_is_deferred_until_queue_drains` | RV2-a, RV2-b | `tests/test_phase2_smooth_reply_reveal.py` |
| `test_RV3_cleanup_guards_abort_new_chat_logout_and_errors` | RV3-a, RV3-b | `tests/test_phase2_smooth_reply_reveal.py` |
| `test_RV4_backend_stream_contract_is_unchanged` | RV4-a | `tests/test_phase2_smooth_reply_reveal.py` |
| `test_RV5_no_storage_or_unsafe_html_and_fallbacks_remain` | RV5-a | `tests/test_phase2_smooth_reply_reveal.py` |
| Full existing suite | RV6-a | `tests/` |

## 7. Risks
- Timers must never update a stale bubble after new chat, logout or a newer thread; guard with `isCurrentStream()`.
- A pending approval after queued text must remove the assistant bubble before showing the pending notice.
- Errors and aborts must resolve the reveal waiter so `sendMessage` cannot hang.
- Reveal must not delay normal replies more than roughly a couple of seconds; keep tick and characters-per-tick bounded.
- Do not introduce `setInterval` leaks or browser storage/unsafe HTML.
