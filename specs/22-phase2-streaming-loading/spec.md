# Spec: Streaming loading experience (Phase 2)

- Feature: 22 Phase 2: Streaming loading experience
- Status: Draft

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Customers already receive safe replies through the web chat stream, but the wait before the first fragment shows only static text, and the delivered fragments are too quick to feel progressive. Show an animated assistant loading indicator as soon as a message is sent, then replace it with one assistant bubble whose safe text grows visibly until the final reply, sources and ticket arrive.

## 2. User stories
- As a customer, I want immediate feedback after I send a message, so that I know the assistant is working before the first words arrive.
- As a customer, I want the answer to appear progressively in one bubble, so that the chat feels responsive instead of waiting for a sudden full reply.
- As a customer, I want the loading indicator to stop when the answer, an error or a fallback arrives, so that the screen never looks stuck.
- As a support lead, I want the existing safe streaming contract to stay intact, so that only the already-validated reply reaches the customer.
- As a customer who prefers reduced motion, I want the loading indicator to remain readable without distracting animation.

## 3. Rules
- SL1: After a signed-in customer sends a message, the web chat must show an animated assistant loading indicator immediately while the reply is pending.
- SL2: The loading indicator must be announced politely to assistive technology and must respect the customer's reduced-motion preference.
- SL3: When the first safe text fragment arrives, the loading indicator must stop and one assistant bubble must appear; later fragments must update that same bubble using safe text, never HTML.
- SL4: When the stream finishes, the same assistant bubble must contain the final safe reply, sources and ticket details.
- SL5: The loading indicator must be hidden and stale assistant content must not remain visible when the stream succeeds, fails, falls back, is aborted, or the customer starts a new chat or logs out.
- SL6: Streaming must keep the existing guarded result, error handling, authentication, message limits, history persistence and non-streaming fallback unchanged. Raw model output must not be sent before validation.
- SL7: A successful stream must deliver multiple ordered text fragments with a small bounded pause so the reply is visibly progressive, and joining the fragments must reproduce the final reply exactly.
- SL8: All earlier Phase 1 and Phase 2 behavior and tests must keep passing unchanged.

## 4. Acceptance criteria
- SL1-a: Given a signed-in customer sends a message, when the request starts, then an animated assistant loading indicator is visible before the first text fragment arrives.
- SL2-a: Given the loading indicator is rendered, when it is inspected, then it has a polite live status and its animation is disabled under reduced motion.
- SL3-a: Given the first safe fragment arrives, when it is rendered, then the loading indicator is hidden and exactly one assistant bubble shows the fragment text.
- SL3-b: Given more safe fragments arrive, when each is rendered, then the same assistant bubble grows and no HTML from the reply is interpreted.
- SL4-a: Given the stream completes, when the final event is handled, then the assistant bubble shows the final reply, sources and ticket once.
- SL5-a: Given the stream fails or falls back to the non-streaming endpoint, when the error or JSON reply is handled, then the loading indicator is hidden and the visible result is not left pending.
- SL5-b: Given a customer starts a new chat or logs out during a stream, when the old stream later delivers fragments, then the new screen is unchanged and no loading indicator remains.
- SL6-a: Given a guardrail rewrite, model failure or empty reply, when the stream runs, then only the existing safe fallback text is streamed and the existing logs are written once.
- SL7-a: Given a successful reply, when its stream events are joined, then there are multiple text fragments, their join equals the final reply, and the added pause keeps a normal reply under two seconds.
- SL8-a: Given the full offline suite, when tests run, then every existing Phase 1 and Phase 2 test still passes unchanged.

## 5. Edge cases
- A very short reply still finishes cleanly even when it fits in one fragment.
- A stream can fail before any fragment arrives; the loading indicator must still be removed.
- A response may be non-streaming JSON instead of an event stream; it must use the existing fallback rendering.
- Reduced-motion users must still see a clear static status while the reply is pending.
- New chat, logout or a newer send during an older stream must not revive the old loading indicator.
- Sources and tickets must appear only in the completed assistant bubble, not in intermediate fragments.

## 6. Not included
- Streaming raw model tokens before the existing guardrails and grounding checks have processed them.
- WebSockets, resumable streams, server-side cancellation commands or replay history.
- Changing customer prompts, tools, guardrails, models, business data, logging format or limits.
- Streaming the staff chat endpoint.
- New dependencies or live model calls in pytest.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| What should be improved in the existing web chat streaming? | Add an animated loading state and make the safe reply visibly stream into the chat. |
| Should raw model tokens be exposed before validation? | No; keep the existing guarded, validated reply behavior. |

## 8. Change log
- v1 (2026-12-22): first version for the Phase 2 streaming loading experience request.
