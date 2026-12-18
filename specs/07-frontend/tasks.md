# Tasks: Frontend (bonus)

- Spec: specs/07-frontend/spec.md
- Plan: specs/07-frontend/plan.md

> Tick each task only after its test passes. Every task names the rule(s) it serves.

## 1. Tests and serving
- [x] T1 Add `tests/test_frontend.py` covering serving, chat flow markers, staff panel markers, polling, empty states, safety and accessibility (FRONTEND1 to FRONTEND4)
- [x] T2 Run the new tests and confirm they fail before feature code (AGENTS.md)
- [x] T3 Serve `/` and `/static` from `create_app` without creating a model or service; test page, CSS and JS return 200 (FRONTEND1, AC1)

## 2. Chat page
- [x] T4 Add `frontend/index.html` with Chat and Staff tabs, labelled message form, thread bar, New chat and staff sections (FRONTEND1, FRONTEND4)
- [x] T5 Add responsive, accessible `frontend/styles.css` with desktop and narrow layouts, cards, focus styles and clear contrast (FRONTEND4)
- [x] T6 Implement thread id via `crypto.randomUUID()`, relative `POST /chat`, message rendering, in-flight disable, empty-message guard, error display and New chat reset (FRONTEND1-a, FRONTEND1-c)
- [x] T7 Render `pending_approval` as a clear waiter notice with pending refund details and keep the same thread usable after a decision (FRONTEND1-b)

## 3. Staff panel
- [x] T8 Add waiting refund cards with Approve and Reject controls, labelled reason input and relative `POST /approve` payload with thread, decision and reason; update pending and chat after response (FRONTEND2-a)
- [x] T9 Add lists for `/tickets`, `/refunds` and `/logs/summary` with friendly empty states, Refresh control, refresh on tab open and three-second polling (FRONTEND2-b, FRONTEND2-c)

## 4. Safety and finish
- [x] T10 Confirm tests find no secrets, key names, authorization headers, absolute API hosts, external URLs, CDN assets or unsafe HTML sinks; render all dynamic text safely (FRONTEND3, FRONTEND3-a)
- [x] T11 Run `uv run pytest -q` and confirm all old and new tests pass (AC5)
- [x] T12 Tick `Bonus: frontend` in `README.md` and document how to open the page after starting the backend (AC1)
- [x] T13 Mark spec Done, tick tasks, commit, push branch, open PR and merge after CI is green (AGENTS.md)
