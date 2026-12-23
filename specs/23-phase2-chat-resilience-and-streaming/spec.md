# Spec: Chat resilience, clean UI and real streaming (Phase 2)

- Feature: 23 Phase 2: Chat resilience, clean UI and real streaming
- Status: Done

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Customers lose access to their saved conversation after closing and reopening the browser tab, see an internal-looking chat identifier in the chat header, and still see the whole answer arrive in one burst after a long wait. Keep customers signed in with a secure browser session cookie, restore their latest conversation automatically on page load, hide the internal chat identifier, polish the customer chat screen, and make the validated reply truly stream over the network instead of being buffered until the function ends.

## 2. User stories
- As a customer, I want to close the tab and return later without logging in again, so that my chat history is still there.
- As a customer, I want my latest conversation restored automatically when I reopen the app, so that I do not have to start over.
- As a customer, I do not want to see an internal chat identifier in the interface, so that the screen looks clean and understandable.
- As a customer, I want a more polished, readable chat screen with useful quick prompts, so that it is easier to ask for help.
- As a customer, I want the reply text to appear progressively as it is delivered, so that the chat feels alive instead of frozen and then suddenly full.
- As a security reviewer, I want the session cookie to be inaccessible to page scripts and cleared on logout, so that the login token is not exposed or left behind.
- As a support lead, I want only the already-validated safe reply to stream, so that the guardrails and grounding checks are not weakened.

## 3. Rules
- CR1: A successful customer login must set an HttpOnly, SameSite=Lax session cookie that works over HTTPS and is not readable by page scripts.
- CR2: Customer-authenticated requests must accept the Authorization bearer token when it is present, otherwise the session cookie; an invalid bearer token must not fall back to the cookie.
- CR3: A session endpoint must return the signed-in customer's id and name when the customer is authenticated by bearer token or session cookie, and must reject unauthenticated requests.
- CR4: Customer logout must revoke the session token from either the bearer header or the cookie and must clear the session cookie.
- CR5: When the customer chat page loads with a valid session cookie, the app must restore the customer identity and latest saved conversation automatically and show the chat screen without requiring login. It must not use browser storage or expose the token to page scripts.
- CR6: The customer chat must not visibly display the internal chat identifier; the existing hidden marker required by earlier static checks may remain hidden from users and assistive technology.
- CR7: The customer chat screen must be visually improved with a clear assistant identity, readable message bubbles, quick-prompt buttons that only fill the message input, a tidy composer and responsive layout, without removing existing controls or changing business behavior.
- CR8: The streaming endpoint must use an asynchronous stream that sends keep-alive comments while the safe reply is pending and pauses asynchronously between safe reply fragments, and must send anti-buffering response headers so deployed streaming flushes chunks progressively.
- CR9: Keep the existing guarded behavior unchanged: only the final validated reply is streamed, raw model output is never sent before validation, and event names and payload shapes stay the same.
- CR10: All earlier Phase 1 and Phase 2 behavior and tests must keep passing unchanged.

## 4. Acceptance criteria
- CR1-a: Given valid customer credentials, when the customer logs in, then the login response sets an HttpOnly SameSite=Lax session cookie and still returns the existing token payload.
- CR2-a: Given a customer has a valid cookie, when a request sends a valid bearer token, then it authenticates with that token; when it sends an invalid bearer token, then it is rejected even though a valid cookie is present.
- CR3-a: Given a valid bearer token or session cookie, when the session endpoint is called, then it returns the customer id and name; otherwise it returns 401.
- CR4-a: Given a signed-in customer, when they log out using a bearer token or the cookie, then the token is revoked, the cookie is cleared, and later requests with the old token or cookie are rejected.
- CR5-a: Given a valid session cookie and saved history, when the page loads, then the app calls the session endpoint, restores the latest conversation, shows the chat screen and does not require login.
- CR5-b: Given no valid session, when the page loads, then the app stays on the entry screen and shows no error.
- CR6-a: Given the chat HTML is inspected, then the thread identifier element is hidden and the customer cannot see the UUID.
- CR7-a: Given the chat screen is open, then it shows the assistant identity, quick-prompt buttons, readable bubbles and the existing controls; clicking a quick prompt fills the message input without sending it.
- CR8-a: Given a reply takes longer than the keep-alive interval, then the stream sends at least one keep-alive comment before the first safe fragment without adding it to the reply text.
- CR8-b: Given a safe reply is delivered, then fragments are emitted by an asynchronous stream with an asynchronous pause between fragments and the final joined text equals the reply.
- CR9-a: Given a guardrail rewrite, failure or empty reply, when streaming runs, then only the existing safe fallback text is streamed and the event shapes are unchanged.
- CR10-a: Given the full offline suite, when tests run, then every existing test still passes.

## 5. Edge cases
- A browser that blocks cookies still works with the in-memory bearer token until the tab closes; the app must not break or show a scary error on startup.
- A session can expire or be revoked between page loads; the app must return to the entry screen without leaving stale chat content.
- Closing the tab during a pending reply must not leave a loading indicator when the page is reopened and history is restored.
- The hidden chat identifier must not be announced by assistive technology.
- A very short reply still finishes cleanly with or without a visible pause.
- The keep-alive comments must be ignored by the existing event parser and never appear in the assistant bubble.

## 6. Not included
- Streaming raw model tokens before the existing guardrails and grounding checks have processed them.
- New dependencies, Redis, WebSockets, resumable streams or background jobs.
- Changing customer login credentials, customer data, prompts, tools, business rules, refund rules, logging format or limits.
- Changing the staff chat endpoint or staff authentication.
- Browser storage for tokens or conversations.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| How should the customer stay signed in after closing the tab? | Use an HttpOnly browser session cookie and restore the latest conversation automatically. |
| Should the internal chat UUID stay visible? | No; hide it from the interface. |
| May raw model tokens be streamed before validation? | No; keep only validated replies and make their delivery stream over the network. |
| What kind of UI improvement is wanted? | Cleaner chat layout, hidden UUID, readable bubbles and quick prompts. |

## 8. Change log
- v1 (2026-12-22): first version for the chat resilience, clean UI and real streaming request.
- v2 (2026-12-22): implementation done; session cookie is always Secure and full suite passes.
