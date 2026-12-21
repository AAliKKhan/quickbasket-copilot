# Spec: Streaming replies bonus (Phase 2)

- Feature: 17 Phase 2 bonus: Streaming replies
- Status: Draft

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Customers using the Phase 2 web chat should see a reply arrive progressively instead of waiting for the whole answer to appear at once. Streaming must not weaken the Phase 2 guardrails: only a reply that already passed the existing safety, grounding, ticket and error handling may reach the browser.

## 2. User stories
- As a customer, I want the assistant's answer to appear as it is delivered, so that the chat feels responsive during a slower reply.
- As a customer, I want the final answer, sources and ticket shown in the same bubble, so that streaming does not change what I can check after the reply finishes.
- As a support lead, I want streamed replies to use the same validated result as normal replies, so that streaming cannot leak unsafe text or bypass limits.
- As a developer, I want the existing non-streaming chat contract to stay unchanged, so that current clients and tests keep working.

## 3. Rules
- S1: A signed-in customer can receive one chat reply incrementally in the web chat through one send action.
- S2: Streaming uses the same guarded, grounded, ticket-aware result as the existing customer chat flow; unvalidated model output is never sent to the browser.
- S3: The existing non-streaming chat request and response contract stays unchanged.
- S4: Streaming keeps the existing login, blank-chat and message-limit behavior, including error statuses, details and single counting of the message.
- S5: The stream delivers ordered text fragments whose concatenation equals the final reply, followed by final metadata for chat ID, reply, sources and ticket.
- S6: A model failure or empty reply streamed to the customer ends with the same safe apology or fallback text and is logged once as the normal flow.
- S7: The web chat shows fragments in one assistant bubble, adds sources and ticket when the reply finishes, and never injects reply text as HTML.
- S8: Starting a new chat, logging out or starting a newer send prevents an older stream from updating the visible chat.
- S9: If the streaming endpoint is unavailable, the web chat falls back to the existing non-streaming chat request.
- P8: All Phase 1 and earlier Phase 2 behavior and tests keep passing unchanged.

## 4. Acceptance criteria
- S1-a: Given a signed-in customer sends a message, when the streaming endpoint responds successfully, then the response is an event stream rather than one JSON document.
- S2-a: Given the guardrails replace a reply, a ticket footer is needed or the model returns an empty reply, when streaming runs, then the streamed fragments and final reply contain only the processed safe result.
- S3-a: Given a client calls the existing chat endpoint, when the request succeeds or fails as before, then its JSON shape, status codes and content are unchanged.
- S4-a: Given no token, a blank chat ID or an exhausted message window, when streaming is requested, then the customer gets the existing 401, 400 or 429 error and no model turn runs for rejected requests.
- S5-a: Given a successful stream, when all text events are joined and compared with the final event, then they match exactly and the final event carries the chat ID, sources and ticket.
- S6-a: Given the model raises an error or returns blank text, when the stream finishes, then the customer receives the safe fallback and the existing error or outbound log event is written.
- S7-a: Given fragments arrive, when the browser renders them, then one assistant bubble updates its text safely and receives sources and ticket only at completion.
- S8-a: Given the customer changes chat or session while a stream is active, when old fragments arrive, then the current screen is not changed.
- S9-a: Given the streaming endpoint returns not found or a non-stream response, when the browser sends a message, then it uses the non-streaming chat request and still renders the reply.
- P8-a: Given the full suite, when tests run offline, then every existing Phase 1 and Phase 2 test still passes unchanged.

## 5. Edge cases
- Replies may contain newlines, punctuation, Unicode and multiple spaces; joining fragments must reproduce the reply exactly.
- An empty reply still finishes with the existing safe fallback.
- A handover ticket footer appears exactly once in the streamed reply and final reply.
- Model source labels and ticket metadata are kept out of intermediate text fragments and sent once in the final event.
- Login, validation and rate-limit failures happen before any streaming body starts, so they remain normal HTTP errors.
- A browser without readable stream support uses the non-streaming fallback.
- Closing or replacing the chat during a stream does not mutate the new chat or show a stale error.

## 6. Not included
- Streaming the legacy staff `/chat` JSON endpoint.
- WebSockets, resumable streams, server-side cancellation commands or replay history.
- Changing customer-agent prompts, tools, guardrails, models, data, logs format or limits.
- Streaming raw model tokens before validation.
- New dependencies or live model calls in pytest.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Which bonus should be built first? | Streaming replies in the web chat. |
| Which base should the bonus branch use? | Start from the current Feature 8 branch; merging Feature 8 remains the user's decision. |

## 8. Change log
- v1 (2026-12-21): first version for the Phase 2 streaming replies bonus based on the client brief and approved bonus choice.
