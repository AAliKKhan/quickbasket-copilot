# Spec: Customer web chat (Phase 2 Feature 7)

- Feature: 15 Phase 2 Feature 7: Customer web chat
- Status: Draft
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Customers can use QuickBasket support from a phone-friendly web page. They sign in with their customer ID and the last four phone digits, chat with the customer assistant, see help sources under answers, receive ticket numbers and statuses when the team takes over, review their own tickets and staff replies, ask for a person, start a fresh chat or log out safely. The page never holds store secrets and only talks to our backend.

## 2. User stories
- As a customer, I want a clear login screen that uses the same customer ID and last four phone digits as the assistant, so that only my own orders, chats and tickets are available.
- As a customer, I want to see my conversation, a message box and a Send button, with a clear working state, so that I know my message is being answered.
- As a customer, I want to see where each answer came from and when a ticket has been created, so that I can trust the reply and know what happens next.
- As a customer, I want a My tickets view with statuses and staff replies, so that I can follow up without contacting the team again.
- As a customer, I want a Talk to a person button, a New chat button and a Log out button, so that I can hand over a problem, start over or end my session.
- As a customer using a phone, I want the page to fit my screen, so that I can read and type comfortably.

## 3. Rules
- W1: A login screen asks for customer ID and the last 4 phone digits, and shows a clear message when login fails.
- W2: A chat screen shows the conversation, a message box and a Send button. While the assistant works, the Send button is disabled and a "typing..." note shows.
- W3: Under each answer, the sources are shown.
- W4: When a ticket is created, the chat shows its number and status.
- W5: A "My tickets" view lists the customer's tickets with status and staff reply.
- W6: A "Talk to a person" button hands the chat to the team with reason `asked_for_human`.
- W7: A "New chat" button starts a fresh chat. A "Log out" button forgets the session.
- W8: The page has no API keys or secrets in it and only talks to our backend. It works on a phone-sized screen.
- P7: All Phase 1 and earlier Phase 2 behavior and tests keep passing unchanged.

## 4. Acceptance criteria
- W1-a: Given the customer chooses customer chat, when the login screen opens, then it asks for customer ID and last 4 phone digits, submits to customer login and shows the backend's clear failure message for wrong details.
- W2-a: Given a logged-in customer, when the chat screen opens, then the conversation, message box and Send button are visible; while a message is being answered, Send is disabled and "typing..." is visible; after the reply, Send works again.
- W3-a: Given a reply whose message used help sources, when it is rendered, then the source labels appear under that answer as plain text and no unrelated sources appear.
- W4-a: Given a chat reply that created or found a ticket, when it is rendered, then the ticket number and status appear with the answer.
- W5-a: Given the customer opens My tickets, when their tickets load, then only their tickets are shown with ticket number, status, summary, order if present and staff reply, with a clear empty state when there are none.
- W6-a: Given the customer presses Talk to a person, when the chat request is sent, then it requests a handover with reason `asked_for_human` and shows the resulting reply and ticket.
- W7-a: Given the customer presses New chat, when it opens, then the conversation is cleared and a fresh chat ID is used; given the customer presses Log out, when it completes, then the session token is discarded, the backend logout is called and the login screen returns.
- W8-a: Given the served page and its browser assets, when inspected, then they contain no API keys, secrets, external URLs or unsafe HTML rendering, every request goes to a same-origin backend path, and narrow-screen styles and accessible labels are present.
- P7-a: Given the full suite, then every existing Phase 1, Phase 2 and staff-page test still passes unchanged.

## 5. Edge cases
- Opening the page or returning to the landing screen never exposes the chat or the customer's tickets before login.
- A wrong customer ID and wrong last four digits show the same clear message from the backend; empty fields are caught before sending.
- The last four digits are treated as text so leading zeros are preserved.
- A failed chat request or expired session shows a clear error without hiding the conversation.
- An answer with no sources shows no sources block; duplicate source labels are shown once.
- A reply with a ticket but an empty or missing reply text still shows a safe fallback and the ticket details.
- Opening My tickets with no tickets shows a clear empty state; a ticket with no staff reply says so.
- Pressing Talk to a person while a reply is already in progress does nothing until the current answer finishes.
- Starting a new chat or logging out while an earlier response is pending never adds the stale reply to the new view.
- The session token lives only in page memory, is never rendered into the page, is never stored in browser storage and is not logged.
- Logging out still forgets the local session if the backend logout request fails.

## 6. Not included
- Changes to customer login rules, assistant answers, tools, guardrails, ticket rules, refunds, logs, database persistence or the staff panel.
- Streaming replies, staff tools in the customer page, customer refund approval or customer status changes.
- Sign-up, password reset, customer profile editing or real payments, SMS, WhatsApp or email.
- A frontend framework, build step, new package, CDN or deployment.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| How should the customer enter the chat? | Sign in on the web page with customer ID and last 4 phone digits before chatting. |
| When are sources and ticket details shown? | Under each answer: help sources when used, and the ticket number and status when a ticket exists. |
| What should Log out and New chat each do? | New chat starts a fresh conversation; Log out ends the session and forgets the token. |
| Should the page keep the token across refreshes? | No. Keep it only for the open page and discard it on logout. |

## 8. Change log
- v1 (2026-12-21): first version for Phase 2 Feature 7 based on the client brief and technical requirements.
