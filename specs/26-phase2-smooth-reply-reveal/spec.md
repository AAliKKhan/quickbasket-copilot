# Spec: Smooth customer reply reveal (Phase 2)

- Feature: 26 Phase 2: Smooth customer reply reveal
- Status: Draft

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
The backend now sends the validated reply through a paced async SSE stream, but the production edge can still coalesce small frames so the browser receives several safe deltas in a burst. Reveal the already-validated safe delta text smoothly in the single assistant bubble so the customer always sees the answer grow progressively, while keeping the server stream, guardrails, event shapes and final content unchanged.

## 2. User stories
- As a customer, I want the validated answer to visibly grow in the assistant bubble even when the network delivers several deltas together, so that the chat feels responsive.
- As a customer, I want the final reply, sources and ticket details to appear once the safe text has finished revealing, so that nothing is skipped or duplicated.
- As a customer, I want the loading indicator to stop as soon as the first safe fragment arrives, so that the wait state never lingers while text is showing.
- As a support lead, I want this to affect display pacing only, so that stream safety, fallbacks, auth and history stay unchanged.

## 3. Rules
- RV1: When safe `delta` text arrives faster than the readable reveal cadence, the browser must reveal queued safe text progressively in one assistant bubble using only safe text rendering; the first safe fragment must still hide the loading indicator immediately.
- RV2: The final assistant content, sources and ticket details must be applied only after the queued safe text finishes revealing, and joining the revealed text must reproduce the validated reply exactly.
- RV3: If the stream ends with no safe text, pending approval, an error, a fallback, an abort, a new chat or logout, any queued reveal must stop or clean up and must not leak stale content or timers into another chat.
- RV4: The server async stream, keep-alive comments, event names, payload shapes, anti-buffering headers and guardrails must remain unchanged.
- RV5: No browser storage, unsafe HTML or new dependencies may be introduced, and non-streaming fallback rendering must stay unchanged.
- RV6: All earlier Phase 1 and Phase 2 behavior and tests must keep passing unchanged.

## 4. Acceptance criteria
- RV1-a: Given a safe delta event arrives, then the loading indicator hides on the first fragment and the assistant bubble shows the start of the text, continuing to reveal queued text in small timed steps.
- RV2-a: Given marked deltas arrive together, then the visible assistant text grows over multiple timed steps and the final bubble, sources and ticket appear only after the reveal queue drains.
- RV2-b: Given the stream completes, then the final assistant text equals the validated reply and sources/ticket details appear once.
- RV3-a: Given the stream is aborted, a new chat starts or logout happens while text is revealing, then pending reveal timers stop and no old text appears in the new screen.
- RV3-b: Given an error or fallback occurs, then any pending reveal stops and the existing error or fallback rendering remains visible without a late overwrite.
- RV4-a: Given backend stream tests and CORS/auth tests run, then all behavior remains unchanged.
- RV5-a: Given frontend static tests run, then the app still avoids browser storage and unsafe HTML and keeps the existing safe DOM helpers.
- RV6-a: Given the full offline suite, then every existing test passes.

## 5. Edge cases
- A very short reply with only one small fragment reveals cleanly and finishes quickly.
- A reply with no delta text before `done` still renders the final safe reply or pending/error behavior.
- An approval-pending `done` event must not leave a stale assistant bubble after any queued reveal drains.
- Rapid stream completion must not make the user wait longer than a couple of seconds for a normal reply.
- Reduced-motion users still see text gradually because this is content pacing, not decorative animation; the loading dots remain static under reduced motion.

## 6. Not included
- Streaming raw model tokens before guardrails and validation.
- Changing the model, prompts, tools, business rules, history, cookies or server stream protocol.
- Changing CSS decoration, adding libraries, or storing anything in browser storage.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Production edge still delivers safe deltas in bursts; how should the UI stay progressive? | Smoothly reveal the already-validated safe text in the existing assistant bubble while keeping the async server stream intact. |
| May raw model tokens be shown to avoid the wait? | No; only final validated safe text may be revealed. |

## 8. Change log
- v1 (2026-12-22): first version after production streaming cadence verification.
