# Phase 2: Durable Customer Sessions and Conversation History

- Status: In Progress

## 1. Goal

Keep customers signed in across requests when the production app runs on multiple serverless instances, and restore their latest conversation after they log in again. Customers should be able to leave, return, and continue where they left off without losing their chat context.

## 2. User stories

- As a customer, I want my login to keep working after the first message, so that I can send several messages to the assistant.
- As a customer, I want the assistant to remember earlier messages in the same chat, even if a later request is handled by another server instance, so that follow-up questions work.
- As a customer, I want to see my last conversation after logging in again, so that I do not have to repeat what I already asked.
- As a customer, I want my conversation to stay private to my account, so that another customer cannot read it.
- As a customer, I want to start a new chat without deleting my old conversation, so that I can return to my previous conversation later.

## 3. Rules

- DS1. Customer login tokens must remain valid across consecutive requests handled by different app instances until the customer logs out or the session expires.
- DS2. Logging out must revoke the session for all app instances, and wrong-login locking and message limits must apply across instances for the same customer.
- DS3. Sessions, login failures, message limits, and conversation transcripts must be stored in shared durable storage when the app is configured for production persistence. They must not depend on a single server's memory or temporary local files.
- DS4. Only a hash of each bearer token may be stored. Tokens must expire and expired tokens must require a new login.
- DS5. Every successful customer chat exchange must save the customer's message and the assistant's reply, including any sources and ticket details, for both normal and streaming replies.
- DS6. The latest saved conversation for the logged-in customer must be returned by an authenticated history endpoint, with messages in chronological order. The customer identity must come only from the bearer token.
- DS7. A customer with no saved conversation must receive an empty history, and one customer must never receive another customer's conversation.
- DS8. The customer web app must load and display the latest saved conversation after login, including sources and ticket details, without using unsafe HTML or browser storage.
- DS9. Starting a new chat must create a new conversation without deleting saved history. Logging out must keep saved history so the next login can restore the latest conversation.
- DS10. When shared persistence is configured, the assistant must reload conversation context after a cold start or instance change so follow-up turns continue the same chat.

## 4. Acceptance criteria

- DS1-a: Given a customer logs in on instance A and sends a message, when the same token sends a second message to instance B, then the second message is accepted and the assistant replies.
- DS2-a: Given a customer logs in on instance A, when they log out on instance B with the same token, then the token is rejected on both instances.
- DS2-b: Given a customer has five wrong login attempts across instances, when they try again on another instance within ten minutes, then the login is locked.
- DS2-c: Given a customer sends the configured maximum number of messages across instances within ten minutes, when they send another message, then it is rate limited.
- DS3-a: Given the app is configured with shared storage, when multiple app instances are created, then they all read and write the same session, rate-limit, and conversation data.
- DS4-a: Given a customer logs in, when the stored session record is inspected, then it does not contain the raw token and an expired token is rejected.
- DS5-a: Given a customer sends a normal message and a streaming message, when the exchanges finish, then both user messages and assistant replies are saved with their sources and ticket details.
- DS6-a: Given a customer has a saved conversation, when they request the latest history with their token, then the response contains the chat ID and messages in chronological order.
- DS6-b: Given a request includes a customer ID that differs from the token identity, when history is requested, then only the token customer's history is considered.
- DS7-a: Given customer C-101 has history and C-102 has none, when C-102 requests latest history, then C-102 receives an empty history and never C-101's messages.
- DS8-a: Given a customer logs in with saved history, when the login succeeds, then the UI sets the saved chat ID and renders all saved messages with sources and tickets.
- DS8-b: Given the frontend is inspected, when history restore is implemented, then it does not use `localStorage`, `sessionStorage`, `innerHTML`, or other unsafe HTML injection.
- DS9-a: Given a customer starts a new chat, when they later log in again without sending a new message, then their previously saved latest conversation is still restored.
- DS10-a: Given a conversation has an earlier turn, when a later turn is handled by a fresh app instance sharing the same persistence, then the model receives the earlier conversation context.

## 5. Edge cases

- The shared database is not configured: local development and offline tests keep using in-memory state and still pass.
- The history endpoint is called before the customer has ever chatted: return an empty history with no error.
- A conversation is saved with no sources or no ticket: history still returns the messages safely.
- The database write for history fails: the chat reply should still be returned and the error logged.
- A stale or logged-out token requests history: return the existing login-required error.
- A new empty chat is opened but no message is sent: it must not replace the last saved conversation.

## 6. Not included

- Moving existing tickets, refunds, and staff store records off their existing local database is a separate feature.
- Cross-customer conversation sharing, conversation deletion, or search over old conversations is not included.
- Changing authentication rules, customer data, or assistant business rules is not included.

## 7. Questions and client answers

| Question | Client's answer |
|---|---|
| Which persistence option should be used? | Managed Postgres, with its connection string added locally and in Vercel. |
| How much history should be restored on login? | The latest saved conversation, including messages, sources, and ticket details. |

## 8. Change log

- v1 (2026-12-22): first version
