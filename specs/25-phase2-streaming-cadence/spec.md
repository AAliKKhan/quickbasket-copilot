# Spec: Visible streaming cadence (Phase 2)

- Feature: 25 Phase 2: Visible streaming cadence
- Status: Done

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Live production verification shows the validated reply is now sent over an async stream with keep-alive comments, but the 12-character fragments at a 30 ms pause still reach the customer edge in only a couple of bursts. Use smaller safe fragments so a normal reply produces enough paced events to be visibly progressive in the browser while staying fast and preserving the existing guardrails.

## 2. User stories
- As a customer, I want the safe reply to visibly grow in several updates, so that I can read it as it arrives instead of seeing it appear almost all at once.
- As a support lead, I want the pacing to stay bounded and the stream contract unchanged, so that short replies stay quick and earlier safety behavior stays intact.
- As a security reviewer, I want only validated reply text to be split and sent, so that smaller fragments never expose raw model output.

## 3. Rules
- SC1: The safe reply must be split into smaller fragments than before, at most six characters where word boundaries allow, so a normal reply yields many ordered fragments whose join still equals the exact validated reply.
- SC2: The pause between fragments must stay within the existing bounded range and the async streaming, keep-alive comments, event names, payload shapes and anti-buffering headers must remain unchanged.
- SC3: Normal replies must still finish streaming in a couple of seconds and short replies must remain quick.
- SC4: All earlier Phase 1 and Phase 2 behavior and tests must keep passing unchanged.

## 4. Acceptance criteria
- SC1-a: Given a 60-character validated reply, when it is split, then there are at least ten ordered fragments, each no longer than its word boundary allows, and joining them reproduces the reply exactly.
- SC2-a: Given the stream endpoint, then it still uses the async generator, keep-alive comments, bounded async pause, unchanged `delta`/`done`/`error` events and anti-buffering headers.
- SC3-a: Given a 300-character reply, when it is streamed with the existing pause, then its total pacing remains under three seconds.
- SC4-a: Given the full offline suite, when tests run, then every existing test still passes unchanged.

## 5. Edge cases
- Long words without spaces may form a fragment longer than the target, but must remain contiguous and reconstruct exactly.
- Empty or whitespace-only replies still return no fragments or safe fallback behavior unchanged.
- Very short replies may produce only one or a few fragments and finish quickly.
- Keep-alive comments must never enter the reconstructed reply.

## 6. Not included
- Streaming raw model tokens before guardrails and validation.
- Changing the model, prompt, tools, guardrails, history, auth, UI styling or the pause constant.
- New dependencies or changing the SSE event format.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Live stream still arrives in a couple of bursts; how should it be fixed? | Send smaller safe fragments so the reply is visibly progressive without changing safety behavior or the stream format. |
| Should the pause constant increase? | No; keep the existing bounded pause and adjust safe fragment size only. |

## 8. Change log
- v1 (2026-12-22): first version after live streaming cadence verification.
- v2 (2026-12-22): reduced fragment target to five characters; full suite passes.
