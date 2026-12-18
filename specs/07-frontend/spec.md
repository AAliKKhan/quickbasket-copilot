# Spec: Frontend (bonus)

- Feature: 07 Frontend (bonus)
- Status: Draft

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket staff need one simple browser page for the support copilot so they can chat with customers and handle the work that needs a human: approve or reject waiting refunds, see tickets and refunds, and check the log summary. The page uses only the existing backend, so the model key stays on the server.

## 2. User stories
- As a support staff member, I want to chat with the copilot in a browser and see both my messages and its replies, so I do not need the terminal.
- As a support staff member, I want a refund that needs approval to be clearly shown, so I know why the chat paused.
- As a support supervisor, I want a staff panel that lists waiting refunds with Approve and Reject controls, tickets, paid refunds and log counts, so I can review and act without calling the API by hand.
- As the project owner, I want the browser page to call only my backend with relative requests and never contain an API key, so the app remains safe to run locally or share as a demo.

## 3. Rules
- FRONTEND1 (Bonus 4): The backend serves a chat page at `/` and its static assets. The chat page has a message list, a message box, a Send button, a visible thread id and a New chat button.
- FRONTEND1-a: A chat message is sent to `POST /chat` with the current `thread_id` and `message`; the thread id is generated in the browser and stays the same for the thread until New chat is pressed.
- FRONTEND1-b: A normal reply is shown as a copilot message. A response with `status` `pending_approval` is shown as a clear waiting-for-staff-approval notice with the pending refund details, and the same chat can continue after staff decide.
- FRONTEND1-c: Form submission is disabled while a request is in flight, empty messages are not sent, and network or HTTP errors are shown to the user without losing the existing messages.
- FRONTEND2 (Bonus 4): The page has a staff panel with a list of waiting refunds, tickets, paid refunds and log summary, and a refresh control.
- FRONTEND2-a: Each waiting refund shows its order, SKU, reason, amount and thread, and has Approve and Reject controls. Reject accepts a reason; Approve and Reject call `POST /approve` with `thread_id`, `decision` and `reason`, show the result, and refresh the lists.
- FRONTEND2-b: Tickets come from `GET /tickets`, paid refunds from `GET /refunds`, and the log summary from `GET /logs/summary`. The staff panel refreshes when opened, after an approval decision, when Refresh is pressed and about every three seconds.
- FRONTEND2-c: Empty lists and a zero log summary show friendly empty states rather than blank or broken output.
- FRONTEND3 (Bonus 4 security): Every request from the page is same-origin and uses a relative path; the browser code contains no API key, no model provider key name, no secret, no external URL and no CDN dependency.
- FRONTEND3-a: User, model and store text is rendered as text, never inserted as HTML, so customer messages or order notes cannot inject markup or script into the page.
- FRONTEND4 (usability): The page works on desktop and narrow screens, has labelled controls, visible focus styles and readable contrast, and does not require any build step.

## 4. Acceptance criteria
- AC1: `GET /` returns the chat page and the page loads its JS and CSS from the same backend; no model or API key is needed to serve them.
- AC2: Chat uses a browser-generated `thread_id`, relative `POST /chat`, renders both sides of the conversation, resets on New chat, and handles `pending_approval` plus errors.
- AC3: The staff panel calls `/tickets`, `/refunds`, `/logs/summary` and `/approve`, polls every three seconds, and has Approve/Reject controls with a rejection reason.
- AC4: Static frontend tests find no secrets, auth headers, absolute API hosts or unsafe HTML injection in the page assets.
- AC5: The full existing API and copilot test suite still passes.
