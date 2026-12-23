# Spec: Tickets, handover and staff desk (Phase 2 Feature 6)

- Feature: 14 Phase 2 Feature 6: Tickets, handover and staff desk
- Status: Done
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket staff need a reliable ticket desk that survives restarts. Customer conversations hand problems to staff as triaged tickets, customers can see only their own ticket status and replies, and staff can work the queue from the terminal: list open tickets by urgency, inspect details, reply, change status, and approve or reject refund review tickets with every refund rule checked again before money moves.

## 2. User stories
- As a customer, I want my handover or refund-review issue saved as a ticket and my own tickets listed safely, so that staff can follow up without exposing internal notes.
- As QuickBasket staff, I want open tickets ordered urgent first then oldest first, with full details on demand, so that I work the most urgent issues first.
- As QuickBasket staff, I want to reply to customers, move tickets through allowed statuses, and approve or reject refund review tickets safely, so that refunds are paid only when still eligible.
- As QuickBasket operations, I want tickets and refunds stored in a SQLite database file across restarts, so that pending work and already-refunded items are never lost or paid twice.

## 3. Rules
- T1: Tickets and refunds are saved in a SQLite database file named in the settings; a new desk or store opened on the same file sees earlier tickets, refunds and ticket numbering, and items already refunded stay refused.
- T2: A ticket has number (`T-0001`), customer ID, optional order ID, category, priority, status, reason, summary (1â€“200 characters), masked chat summary (at most 500 characters), created and updated times, staff reply and internal note. A refund ticket also has SKU, amount and refund reason.
- T3: Ticket statuses are `open`, `in_progress`, `waiting_on_customer`, `resolved`, `closed`, with only these changes allowed: `open` â†’ `in_progress`, `waiting_on_customer`, `resolved`; `in_progress` â†’ `waiting_on_customer`, `resolved`; `waiting_on_customer` â†’ `in_progress`, `resolved`; `resolved` â†’ `closed`, `in_progress`; `closed` â†’ nothing. Invalid changes are refused clearly.
- T4: Ticket reasons and default priorities are exactly `not_found` normal, `asked_for_human` normal, `refund_review` high, `safety` urgent, `legal` high, `chat_flagged` high, `tool_error` normal. A requested priority can raise but never lower the reason priority.
- T5: Asking for a person is detected from the exact phrase list regardless of capital letters and extra spaces, after safety and legal checks.
- T6: Every new customer ticket is triaged and keeps the higher of the reason priority and triage priority, with triage values stored; a triage failure still leaves the ticket with reason defaults.
- T7: A customer has at most one open ticket per order, or per reason when no order is linked. A second matching request returns the existing ticket with `existing: true` and adds a masked follow-up note.
- T8: Customer refund checks apply every Phase 1 refund rule to the customer's own order: ineligible is refused with the reason and nothing created; eligible at or below Rs 1,000 is paid with a refund number; eligible above Rs 1,000 pays nothing and creates a high-priority `refund_review` ticket.
- T9: A chat reply carrying a ticket ends with the ticket number, its status and the exact sentence `Our team replies within 24 hours.`
- T10: Customers see only their own tickets and only ticket number, status, summary, order ID and staff reply. Internal notes, contact data and other customers' tickets are never returned.
- T11: Staff terminal commands list open tickets urgent first then oldest first, show one ticket's full details, reply (status becomes `waiting_on_customer`), change status under T3, and approve or reject refund tickets. Approving rechecks every refund rule before payment; an ineligible approval pays nothing and shows why.
- T12: New log events remain `ticket_created`, `ticket_updated`, `escalated` (with reason), `refund_paid` and `refund_ticket` with customer IDs from customer flows.
- T13: Customers can never approve refunds or change ticket status.
- P7: All Phase 1 and earlier Phase 2 behavior and tests keep passing unchanged.

## 4. Acceptance criteria
- T1-a: Given a desk on a temporary SQLite file, when a ticket is created and a new desk opens the same file, then the ticket, its fields and next ticket number persist.
- T1-b: Given a store on a temporary SQLite file, when a refund and a Phase 1 ticket are created and a new store opens the same file, then both persist and the same item line is still refused as already refunded.
- T2-a: Given a created ticket, when inspected, then it has every required field, ISO timestamps, masked/truncated chat summary, and refund tickets also carry SKU, amount and refund reason.
- T2-b: Given an invalid summary, category or priority, or an unknown ticket ID, when creating or reading, then a clear error or `None` is returned without crashing.
- T3-a: Given each status, when a move allowed by the table is requested, then it succeeds and `updated_at` changes; when a disallowed move or unknown status is requested, then it returns `{"ok": false, "error": ...}` and status stays unchanged.
- T4-a: Given a reason and an optional requested priority, when created, then the stored priority is the higher of the two and invalid values are refused.
- T5-a: Given safety, legal and person phrases with mixed case/extra spaces, when handover is detected, then priority order is safety, legal, asked_for_human, and unrelated whole words do not match.
- T7-a: Given an open ticket for a customer and order (or no order with the same reason), when another matching request arrives, then the same ticket ID and status are returned with `existing: true`, a masked note is appended and no duplicate open ticket exists.
- T7-b: Given a different reason without an order or a different order, when a ticket is requested, then a new ticket is created.
- T8-a: Given refund paths, when requested through the customer tool, then refused, paid, and over-1000 review ticket outcomes match the contract and only eligible small refunds pay.
- T10-a: Given tickets for several customers, when one customer lists tickets, then only their own appear and every item has only the five safe fields; internal notes are absent.
- T11-a: Given open tickets with different priorities and ages, when staff list them, then urgent comes first and oldest comes first within a priority.
- T11-b: Given a refund ticket, when staff approve and the item is still eligible, then a refund is issued and the ticket is resolved; when no longer eligible, then nothing is paid, the reason is shown and the ticket is not resolved.
- T11-c: Given a refund ticket, when staff reject with a reason, then the reason is saved as the staff reply and the ticket is resolved.
- T11-d: Given staff terminal commands, when invoked against a temporary database, then list, show, reply, status, approve and reject work and errors return non-zero.
- T13-a: Given customer-facing routes and tools, when inspected, then no customer route or tool approves refunds or changes ticket status.

## 5. Edge cases
- Reopening the same database continues ticket and refund numbering without duplicates.
- A chat summary with phone, CNIC, email or card data is masked before storage and cut to 500 characters.
- A follow-up note is masked and appended without losing earlier notes.
- A refund ticket created when eligible can become ineligible by approval time (for example the refund window passed or another refund was paid); approval then refuses and pays nothing.
- Missing ticket IDs, short or whitespace-only summaries, blank customer IDs, invalid order IDs and malformed status changes return clear errors.
- SQLite parent folders are created; `:memory:` keeps the existing isolated behavior.
- Staff reply on a missing ticket and status changes on closed tickets return clear errors and non-zero CLI codes.

## 6. Not included
- Customer web chat UI (Feature 7).
- Phase 2 live evals and attack runs (Feature 8).
- Ticket search, assigning staff, priority deadlines, overdue bonuses, hybrid search or deployment.
- Customer self-service refund approval or status changes (T13).
- Changing Phase 1 staff copilot refund approval rules (G8).

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should tickets and refunds share one SQLite database file? | Yes, both use the `DB_PATH` file setting; separate tables keep ticket desks and Phase 1 store tickets independent. |
| Should a follow-up on the same order with no new order keep the same ticket? | Yes, one open ticket per customer per order; when no order is linked, one per customer per reason. |
| Should customer ticket responses expose notes or refund fields? | No; only number, status, summary, order ID and staff reply. |

## 8. Change log
- v1 (2026-12-21): first version for Phase 2 Feature 6 based on the client brief and technical requirements.

