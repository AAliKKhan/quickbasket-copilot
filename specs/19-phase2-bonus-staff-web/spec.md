# Phase 2 Bonus: Staff Web Page

- Status: Done

## Goal

Let signed-in staff handle Phase 2 customer tickets from the existing staff web page: see active tickets, reply to customers, and approve or reject refund-review tickets. The page must use the existing staff login and the Phase 2 ticket desk instead of duplicating business rules in the browser.

## Requirements

- SW1. The existing `/staff` page and every new staff ticket endpoint require the existing staff session. Requests without a valid session are rejected and the page sends the user to `/staff/login`.
- SW2. The staff page lists active Phase 2 customer tickets from `TicketDesk.open_tickets()` in its working order: overdue first, then by priority and age. Each ticket shows its ID, priority, status, category, customer, order, summary, existing staff reply or internal note, reply timing, and refund details when present.
- SW3. Staff can reply to a listed ticket from the page. A non-blank reply is saved with `TicketDesk.reply()` and changes the ticket to `waiting_on_customer`. Blank replies are rejected without changing the ticket.
- SW4. Staff can approve a refund-review ticket from the page. Approval uses the existing `approve_refund_ticket()` flow so store refund limits and duplicate protection still apply; the refund is recorded and the ticket resolves.
- SW5. Staff can reject a refund-review ticket from the page with a non-blank reason. Rejection uses the existing `reject_refund_ticket()` flow, saves the reason, and resolves the ticket without paying a refund. Blank reasons are rejected.
- SW6. Ticket API failures leave persisted data unchanged and show a clear message in the staff status area. Successful actions refresh the ticket list, paid refunds, and log summary.
- SW7. The existing staff login/logout, waiting refund approvals, Phase 1 `/tickets` list, paid refunds, log summary, routes, and JSON contracts remain unchanged.
- SW8. All dynamic ticket content is rendered with safe DOM creation and `textContent`; the page must not use HTML injection sinks. Reply and rejection drafts survive the automatic status refresh and are cleared after a successful send.
- SW9. Automated tests cover authentication, listing, reply validation/persistence, approve/reject behavior, ordering/overdue information, frontend safety and endpoints, and existing regressions; the full test suite passes.

## Acceptance

- Signed-in staff see Phase 2 tickets on `/staff`, including overdue and reply-time context.
- Sending a reply persists it and updates ticket status; a blank reply is refused.
- Approving a refund-review ticket creates the refund through the store rules; rejecting requires a reason and creates no refund.
- Unauthenticated calls to the new endpoints fail, existing staff features still work, and `uv run pytest` passes.
