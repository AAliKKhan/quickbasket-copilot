# Plan: Streaming loading experience (Phase 2)

- Spec: specs/22-phase2-streaming-loading/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Keep the existing guarded `/api/chat/stream` contract, but improve the wait and delivery inside the customer web chat. The existing typing note becomes a real animated loading indicator with accessible dots. The first safe `delta` hides that indicator and creates one assistant bubble; later deltas update the same bubble. The existing stream delay and fragment size are tuned slightly so the validated reply is visibly progressive while staying fast. All cleanup runs in the existing send `finally` path, so errors, fallbacks, new chat and logout cannot leave a stale loading state.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `templates/index.html` | Changed | Adds a text label and three animated dots inside the existing typing status. |
| `frontend/styles.css` | Changed | Styles the dots, adds a small pulse animation and disables it for reduced motion. |
| `frontend/app.js` | Changed | Shows/hides the animated loading state, hides it on the first delta, and keeps one assistant bubble. |
| `copilot/api.py` | Changed | Tunes fragment size and delay so safe text is visibly progressive. |
| `tests/test_phase2_streaming_loading.py` | New | Offline static and backend tests for SL1-SL8. |
| `specs/22-phase2-streaming-loading/*` | New | Spec, plan and task tracking. |

## 3. Data
- The loading indicator remains the existing `typing-status` element with `role="status"` and `aria-live="polite"`.
- Its text label keeps the existing `typing...` description; the three dots are decorative and marked `aria-hidden="true"`.
- No new API data, storage or browser storage is introduced.
- SSE event shapes remain unchanged:
```
event: delta
data: {"text": "safe fragment"}

event: done
data: {"chat_id": "...", "reply": "...", "sources": [], "ticket": null}
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `showTypingStatus()` | none | shows the loading indicator | SL1, SL2 |
| `hideTypingStatus()` | none | hides the loading indicator and clears stale text | SL3, SL5 |
| `setSending(value)` | boolean send state | updates controls and loading visibility | SL1, SL5 |
| `sendMessage(message)` | customer message | streams one reply into one bubble | SL3-SL7 |
| `_reply_chunks(text)` | safe reply text | ordered fragments whose join equals the reply | SL7 |
| `_stream_customer_chat(...)` | backend turn details | SSE deltas followed by `done` | SL6, SL7 |

Frontend details:
- Add `typingLabel` and `typingDots` element refs; keep the existing `typing-status` id and live-region attributes.
- `showTypingStatus` sets the label to `typing...`, shows the dots and unhides the status.
- `hideTypingStatus` clears the label, hides the dots and hides the status.
- On the first non-empty `delta`, call `hideTypingStatus()` before updating the assistant bubble.
- Keep the existing `finally` block calling `setSending(false)`, which hides the indicator on success, error, fallback, abort, new chat and logout.
- Keep the existing `AbortController`, stale-stream checks and safe DOM `textContent` rendering.

Backend details:
- Keep the final validated reply as the only source of text.
- Use smaller fragments and a slightly longer bounded pause so the safe reply visibly grows without slowing normal replies by more than a moment.

## 5. Screens
The customer chat screen stays the same. While a reply is pending, the typing note below the message list shows `typing...` with three pulsing dots. When text arrives, the note disappears and one Copilot bubble grows from the first fragment to the final reply, then receives sources and ticket details.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_SL1_loading_indicator_is_present_and_animated` | SL1-a, SL2-a | `tests/test_phase2_streaming_loading.py` |
| `test_SL2_frontend_hides_loading_on_first_delta_and_cleans_up` | SL3-a, SL5-a, SL5-b | `tests/test_phase2_streaming_loading.py` |
| `test_SL3_streaming_is_visible_and_reconstructs_reply` | SL7-a | `tests/test_phase2_streaming_loading.py` |
| `test_SL4_existing_safe_stream_contract_stays_intact` | SL4-a, SL6-a | `tests/test_phase2_streaming_loading.py` |
| `test_SL5_reduced_motion_disables_dot_animation` | SL2-a | `tests/test_phase2_streaming_loading.py` |
| `test_SL6_frontend_has_no_unsafe_rendering_or_storage` | SL3-b, SL8-a | `tests/test_phase2_streaming_loading.py` |
| Full existing suite | SL8-a | `tests/` |

## 7. Risks
- Adding `display` to the typing note could override the `hidden` attribute; the existing global `[hidden]` rule must keep it hidden.
- Clearing the whole typing element would remove the animated dots; update only its label and dot visibility.
- Faster fragment loops must keep tests fast and replies under the bounded delay described in the spec.
- The frontend must keep using safe DOM helpers and must not add browser storage or HTML injection.
- Keep the existing `/api/chat` fallback and old static test markers intact.
