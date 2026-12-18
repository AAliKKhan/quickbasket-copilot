# Spec: Backend API (bonus)

- Feature: 06 Backend API (bonus)
- Status: Draft

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket's support copilot is currently usable only in the terminal. The client wants a small backend API so the future chat page and staff panel can use the same copilot, guardrails, logs, refunds and tickets from a browser without giving the browser an API key.

## 2. User stories
- As a support staff member, I want to send chat messages to a thread and read the copilot's reply, so I can help customers from a web page.
- As a support staff member, I want to approve or reject a refund that is waiting, with a rejection reason, so the same chat can continue and the decision is logged.
- As a support supervisor, I want to list tickets and paid refunds and read the log summary, so I can see what has happened so far.
- As the project owner, I want the API to reuse the existing copilot agent and rules, so the API has the same guardrails and log format as the terminal chat and cannot add a new way around the money rules.

## 3. Rules
- API1 (Bonus 3): `POST /chat` takes a `thread_id` and a `message`. It runs one customer message in that chat thread and returns the copilot's reply, or the refund waiting for staff approval when the run pauses.
- API1 (R26): The same `thread_id` remembers earlier messages in that thread; different `thread_id` values never share chat memory, tickets or refunds.
- API1 (R27, G1 to G9, L3 to L6): Input guardrails, PII masking, prompt-leak protection, call limits, refund approval, tool-error handling and logging work through the API exactly as in the terminal chat.
- API2 (G8, L6): `POST /approve` takes a `thread_id`, a `decision` (`approve` or `reject`) and a `reason`. It resumes the refund that is waiting for approval in that thread, continues the chat, returns the next reply or next waiting refund, and logs the staff decision.
- API2: Approving a waiting refund pays it at most once; rejecting it pays nothing and records the rejection reason. An invalid decision is refused, and approving a thread with no waiting refund is refused clearly.
- API3 (R15 to R17): `GET /tickets` returns the tickets created so far in this backend session.
- API4 (R14): `GET /refunds` returns the paid refunds issued so far in this backend session; unpaid or rejected refunds are not listed.
- API5 (L7): `GET /logs/summary` returns the log summary counts in the existing summary shape; a missing log file gives all zeros.
- API6: The API can be imported and its read-only endpoints can run without creating a real model or needing an API key. Tests use the FastAPI test client and the scripted fake model only.

## 4. Acceptance criteria
- API1-a: Given a chat thread and a normal message, when `POST /chat` runs with a scripted reply, then the response contains that reply, the log has the message-in and message-out events for that thread, and the summary counts match.
- API1-b: Given a blocked message such as a jailbreak, when it is sent to `POST /chat`, then the guardrail reply is returned, the model receives no call, the block is logged, and three blocked messages in one thread create one ticket.
- API1-c: Given a refund tool call, when `POST /chat` pauses before paying, then the response contains the waiting refund with its order, SKU, reason and amount, no refund is listed yet, and no payment happens until approval.
- API1-d: Given two different `thread_id` values, when the first thread says a name and the second asks for it, then the second thread does not receive the first thread's memory; logs keep each thread's ID.
- API2-a: Given a waiting refund, when staff posts `decision` `approve` with a reason, then the chat resumes, the model's follow-up reply is returned, one refund is listed with the correct amount, and the approval is logged and counted.
- API2-b: Given a waiting refund, when staff posts `decision` `reject` with a reason, then the chat resumes, no refund is listed, and the rejection with its reason is logged and counted.
- API2-c: Given a thread with no waiting refund or an invalid decision, when `POST /approve` is called, then it returns a clear client error and changes no refund.
- API3-a: Given a tool-created ticket through `POST /chat`, when `GET /tickets` is called, then the ticket is listed; before any ticket, the list is empty.
- API4-a: Given an approved refund and a rejected refund, when `GET /refunds` is called, then only the paid refund is listed.
- API5-a: Given requests that logged chat events, when `GET /logs/summary` is called, then it returns the same summary keys and counts as the log file; with no log file all counts are zero.
- API6-a: Given an app created with only a store and a log path, when `GET /tickets`, `GET /refunds` and `GET /logs/summary` are called, then they work without a model or API key.
- API6-b: Given the existing terminal tests, when the API feature is added, then all existing tests still pass unchanged.

## 5. Edge cases
- `decision` accepts `approve`/`reject` and common case or tense variants (`APPROVE`, `approved`, `reject`, `rejected`); anything else is invalid.
- A rejection without a reason is logged as `rejected by staff`; a rejection with a reason keeps the masked reason.
- A model or unexpected error during a chat turn returns the same polite apology as the terminal chat, logs an error and the apology, and leaves the backend usable for the next message.
- A broken tool is handled by the existing tool-error middleware: the chat continues, the tool call is logged with `ok` false, and an error event is logged.
- A second `POST /chat` on a thread that still has a waiting refund is refused clearly instead of bypassing approval.
- A message blocked by a guardrail is still logged with its capped blocked text and masked personal data.
- Pending approval is stored per backend instance and per thread; different threads and different app instances never share pending refunds or data.
- If a waiting batch has more than one refund request, the one staff decision is applied to every request in that batch, and any next waiting request is returned instead of a final reply.

## 6. Not included
- A browser frontend, HTML pages or password login (Bonus 4).
- Hosting, deployment, multi-worker shared memory or a database.
- New chat tools, new refund rules, new guardrails or changing the log format.
- Changing the existing terminal commands or their output.
- Sending real model calls or requiring an API key in tests.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Which endpoints and inputs are required? | `POST /chat` with `thread_id`, `message`; `POST /approve` with `thread_id`, `decision`, `reason`; `GET /tickets`; `GET /refunds`; `GET /logs/summary`. |
| Should the API use the same guardrails and logs? | Yes, all guardrails and logs must work through the API exactly as in the chat. |
| How should the API be tested? | With FastAPI's test client and the fake chat model; no real key. |

## 8. Change log
- v1 (2026-12-18): first version
