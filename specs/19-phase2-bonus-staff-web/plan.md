# Plan: Phase 2 Staff Web Bonus

## Approach

Add authenticated staff ticket actions to the FastAPI app and a customer-ticket section to the existing staff page. Reuse `TicketDesk` and the ticket refund functions for all persistence and rules. Keep the legacy staff sections and their endpoints intact.

## Backend

- `copilot/api.py`
  - Add request bodies `StaffReplyRequest(text: str)` and `StaffRejectRequest(reason: str)`.
  - Add `GET /staff/tickets`, protected by `require_staff`: return active tickets from `desk.open_tickets()` with `reply_timing(ticket)` fields merged into each copy. Do not mutate stored tickets.
  - Add `POST /staff/tickets/{ticket_id}/reply`: trim text, reject blank text with HTTP 400, then call `desk.reply(ticket_id, text)`. Map action errors to HTTP 404 when the ticket is missing and HTTP 400 for other failures.
  - Add `POST /staff/tickets/{ticket_id}/approve`: call `approve_refund_ticket(desk, store, ticket_id)` and return its result; map errors the same way.
  - Add `POST /staff/tickets/{ticket_id}/reject`: trim the reason, call `reject_refund_ticket(desk, ticket_id, reason)`, and map errors the same way.
  - Keep all existing routes and response shapes unchanged.

## Frontend

- `templates/staff.html`
  - Add a full-width "Customer tickets" panel with `id="desk-tickets-list"` before the existing panels.
- `frontend/staff.js`
  - Add state for desk tickets, busy ticket IDs, reply drafts, and rejection drafts plus an element reference for the new list.
  - Render tickets with safe element creation and `textContent`. Show ticket metadata, reply timing/overdue state, refund details, existing reply/note, a reply form, and approve/reject controls for refund-review tickets with a SKU.
  - Keep drafts in `Map`s and restore them during polling re-renders; clear them after successful actions.
  - Add `replyToTicket(ticketId, text)` and `decideTicketRefund(ticketId, decision, reason)` using explicit relative fetch paths under `/staff/tickets/`, with busy disabling, status messages, and refresh after success.
  - Fetch `/staff/tickets` in `refreshStaff()` and render the list during initial load.
- `frontend/styles.css`
  - Add only small spacing/wrapping styles needed for ticket cards and textareas.

## Tests

- Add `tests/test_phase2_staff_web_bonus.py` covering:
  - unauthenticated `/staff/tickets` GET, reply, approve, and reject requests are rejected;
  - listing returns active desk tickets in overdue/priority/age order with timing fields and excludes resolved tickets;
  - successful and blank replies, status transition to `waiting_on_customer`, and missing-ticket 404;
  - approving a refund-review ticket pays within policy and resolves it;
  - rejecting with a reason resolves without payment, and blank rejection is refused;
  - rejecting an ineligible refund ticket leaves it unchanged;
  - staff page includes the customer ticket section and frontend script keeps safe DOM APIs, required endpoints, draft handling, and no forbidden sinks/secrets.
- Run the full test suite to confirm Phase 1 and Phase 2 regressions stay green.
