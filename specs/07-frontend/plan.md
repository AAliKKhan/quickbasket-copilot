# Plan: Frontend (bonus)

- Spec: specs/07-frontend/spec.md
- Branch: `bonus/frontend`

## 1. Files
- `frontend/index.html`: one page with header, two tabs (Chat and Staff panel), accessible labels and no external assets.
- `frontend/styles.css`: responsive plain CSS using a system font stack, green produce-inspired palette, card layout, focus rings and mobile stacking.
- `frontend/app.js`: plain browser JS in an IIFE using relative `fetch()` calls, DOM creation with `textContent`, `crypto.randomUUID()`, and a 3-second staff refresh interval.
- `copilot/api.py`: serve `/` with the page and mount `/static` for `styles.css` and `app.js`; keep all existing API routes and lazy model behavior unchanged.
- `tests/test_frontend.py`: static asset, HTTP serving, flow-marker and security checks.
- `specs/07-frontend/tasks.md`, `README.md`, `specs/07-frontend/spec.md`: progress, run instructions and completion state.

## 2. Page structure
- Header: product title and short subtitle.
- Tab buttons: `Chat` and `Staff panel`, with `aria-selected`, tab panel visibility and keyboard-friendly buttons.
- Chat tab:
  - Thread bar showing the current thread id and a `New chat` button.
  - Message list (`role="log"`, `aria-live="polite"`) with nested text-only message bubbles for user, copilot, pending notice and error.
  - Form with labelled message input and `Send` button; disabled during a request; input cleared only after a successful send attempt begins.
- Staff tab:
  - Status line and `Refresh` button.
  - Waiting refunds section: cards keyed by thread id with order, SKU, reason, amount, description and thread; `Approve` button and `Reject` button plus labelled reason input. Batch pending refunds show a count and all details.
  - Tickets section: cards showing ticket id, summary, category, priority and linked order (or `None`).
  - Paid refunds section: cards showing refund id, order, SKU, reason and amount.
  - Log summary section: grid of all eight summary labels and counts.

## 3. State and behavior
- State object holds `threadId`, `sending`, `pendingByThread` (list of pending refunds per thread), `tickets`, `refunds`, `summary`, and `staffBusyThreads`.
- `newThread()` sets `crypto.randomUUID()`, updates the visible id and resets only chat messages for the new thread; pending refunds stay in the staff panel until decided.
- Chat submit sends `POST /chat` JSON `{thread_id, message}`; response `status === "pending_approval"` adds a pending notice and stores `pending_refunds` (or `pending_refund`) under `thread_id`; otherwise adds the reply.
- Approve sends `POST /approve` JSON `{thread_id, decision: "approve", reason: ""}`; Reject reads the reason input and sends `decision: "reject"` with the reason. Response `status === "pending_approval"` replaces that thread's pending list; `status === "reply"` removes it. Show resumed reply in the chat if it belongs to the visible thread, then refresh staff data.
- Staff refresh uses `Promise.all` of relative `GET /tickets`, `/refunds`, `/logs/summary`; failures show a friendly error but do not clear existing data.
- Poll with `setInterval(() => { void refreshStaff(); }, 3000)` and refresh when the Staff tab is opened.
- All dynamic strings are placed with `textContent` or `document.createElement`; no `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `eval` or inline event handlers.

## 4. API serving
- Define `FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"`.
- In `create_app`, mount `/static` with `StaticFiles(directory=FRONTEND_DIR, check_dir=False)` and add `GET /` returning `FileResponse(FRONTEND_DIR / "index.html")`.
- `GET /` must not create a store model or service.

## 5. Tests first
- `tests/test_frontend.py` uses `tmp_path` log path, `Store(today="2026-12-21")`, `create_app(store=store, log_path=...)` without a model and FastAPI `TestClient`.
- Tests assert:
  - `/`, `/static/styles.css`, `/static/app.js` return 200 and expected content types; root works without model/key.
  - HTML has labelled chat form, thread display, New chat, tabs and staff sections.
  - JS has relative endpoints, `crypto.randomUUID()`, `textContent`, no external host, no secrets/auth header, no unsafe HTML sinks, polling ~3000ms, approve/reject payload fields and empty/error states.
  - Existing API tests remain untouched and green.
- Run `uv run pytest tests/test_frontend.py -q`, confirm failure before implementation, commit failing tests, then implement.

## 6. Finish
- Run `uv run pytest -q` for all tests.
- Tick tasks as each passes, tick `Bonus: frontend` in README and document opening `http://127.0.0.1:8000/` after the backend command.
- Mark spec Done, commit, push, open PR from template, wait for green CI, merge and delete branch.
