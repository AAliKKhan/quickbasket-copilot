# Plan: Backend API (bonus)

- Spec: specs/06-backend-api/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
- Extract the existing streaming and approval-interrupt helpers from `copilot/cli.py` into a shared `copilot/service.py` so the terminal and the API use the same agent, middleware, logging and approval resume flow.
- Add `ChatService` in `copilot/service.py`: it owns one agent (from the model and store passed in), per-thread locks, and the pending approval actions for each thread. `chat` invokes a human message; `approve` resumes with `Command(resume={"decisions": [...]})`; both return a small JSON-ready result dict.
- Add `copilot/api.py` with `create_app(model=None, store=None, log_path="logs/copilot.jsonl")` and a module-level `app = create_app()`. Routes are thin FastAPI wrappers: `POST /chat`, `POST /approve`, `GET /tickets`, `GET /refunds`, `GET /logs/summary`.
- Keep model and store creation lazy and separate: read-only routes only need the store (or just the log file), `/chat` and `/approve` create the service with `get_model()` only when no model was injected. Tests inject `ScriptedChatModel` and `Store(today="2026-12-21")`.
- Add `fastapi` and `uvicorn` to runtime dependencies and `httpx` to the dev group, then write `tests/test_api.py` first with `TestClient` and the fake model.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/service.py` | new | shared stream/approval helpers (`APOLOGY`, `tool_steps`, `interrupt_actions`, `collect_stream`) and `ChatService` with `chat`, `approve`, pending approval handling and error logging |
| `copilot/api.py` | new | FastAPI request models, `create_app`, lazy backend setup, the five routes, HTTP error mapping |
| `copilot/cli.py` | change | import the shared helpers from `copilot/service.py`; terminal behaviour unchanged |
| `tests/test_api.py` | new | TestClient tests for API1 to API6 using `ScriptedChatModel` |
| `pyproject.toml`, `uv.lock` | change | add `fastapi`, `uvicorn`, and dev `httpx` |
| `README.md` | change | tick `Bonus: backend (FastAPI)` and document how to run the API |
| `specs/06-backend-api/spec.md` | change | set status to Done when all tests pass |

## 3. Data
- No changes to `data/`. No new files on disk except the existing JSON Lines log at `log_path`.
- Per thread, `ChatService` keeps:
  ```json
  {"pending": {"chat-1": [{"name": "issue_refund", "args": {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}}]}}
  ```
  The real structure is a dictionary of pending raw interrupt actions per thread and a dictionary of locks; there are no module-level mutable data containers.
- `POST /chat` reply response:
  ```json
  {"thread_id": "chat-1", "status": "reply", "reply": "Hello!", "message": "Hello!", "approval_required": false, "pending_refund": null, "pending_refunds": [], "pending": null}
  ```
- `POST /chat` approval-paused response:
  ```json
  {"thread_id": "chat-1", "status": "pending_approval", "reply": null, "message": null, "approval_required": true, "pending_refund": {"tool": "issue_refund", "name": "issue_refund", "args": {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}, "description": "...", "order_id": "QB-1001", "sku": "F-102", "reason": "damaged", "amount": 520}, "pending_refunds": ["..."], "pending": {"...": "..."}}
  ```
- `POST /approve` request: `{"thread_id": "chat-1", "decision": "approve", "reason": "checked"}`. Response has the same shape as `/chat` (a normal reply or the next waiting refund).
- `GET /tickets` returns the store's list of ticket dicts; `GET /refunds` returns the store's list of paid refund dicts; `GET /logs/summary` returns the exact `summarize_logs` dict keys.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `collect_stream(agent, payload, config, print_fn, seen_tool_ids)` | agent, payload, config, print callback, seen tool ids | `(reply, actions)` after streaming updates | R27, G8, reuse |
| `ChatService.chat(thread_id, message)` | thread id and message text | response dict with reply or pending refund | API1, R26, G1 to G9 |
| `ChatService.approve(thread_id, decision, reason)` | thread id, decision string, optional reason | response dict after resuming the paused run | API2, G8, L6 |
| `_normalize_decision(raw)` | decision text | `"approve"`, `"reject"` or `InvalidDecisionError` | API2 |
| `_pending_payload(action, store)` | raw interrupt action and store | JSON-ready waiting-refund dict | API1-c |
| `create_app(model=None, store=None, log_path="logs/copilot.jsonl")` | optional injected model/store, log path | configured FastAPI app | API1 to API6 |
| `Backend.store()` | none | existing or lazily created store | API3, API4, API6 |
| `Backend.service()` | none | existing or lazily created `ChatService` using injected or real model | API1, API2, API6 |
| route handlers | request body / none | JSON response or `HTTPException` | API1 to API5 |

HTTP error mapping:
- invalid decision -> `400` (`InvalidDecisionError`)
- no waiting refund for the thread -> `409` (`NoPendingApprovalError`)
- `/chat` while that thread still has a waiting refund -> `409` (`ApprovalPendingError`)
- missing runtime configuration from `get_model` / `Store` -> `503` with a non-secret message

## 5. Screens
No browser screen in this feature. The API is exercised with `uvicorn copilot.api:app --reload --port 8000` and interactive docs at `/docs`; the terminal chat commands stay the same.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_API1a_chat_replies_logs_and_summarizes` | API1-a | `tests/test_api.py` |
| `test_API1b_chat_guardrail_blocks_before_model_and_three_strikes_ticket` | API1-b | `tests/test_api.py` |
| `test_API1c_refund_pauses_with_pending_refund_details` | API1-c | `tests/test_api.py` |
| `test_API1d_threads_keep_separate_memory_and_log_ids` | API1-d | `tests/test_api.py` |
| `test_API2a_approve_resumes_pays_once_and_logs_decision` | API2-a | `tests/test_api.py` |
| `test_API2b_reject_resumes_records_reason_and_pays_nothing` | API2-b | `tests/test_api.py` |
| `test_API2c_invalid_decision_and_no_pending_are_client_errors` | API2-c | `tests/test_api.py` |
| `test_API3a_tickets_endpoint_lists_created_tickets` | API3-a | `tests/test_api.py` |
| `test_API4a_refunds_endpoint_lists_only_paid_refunds` | API4-a | `tests/test_api.py` |
| `test_API5a_logs_summary_matches_log_file_and_missing_file_is_zero` | API5-a | `tests/test_api.py` |
| `test_API6a_read_only_routes_work_without_model_or_key` | API6-a | `tests/test_api.py` |
| `test_API6b_existing_tests_still_pass` | API6-b | existing test suite |
| `test_API_edge_broken_model_gets_apology_and_stays_usable` | edge case: model error | `tests/test_api.py` |
| `test_API_edge_chat_while_approval_pending_is_conflict` | edge case: pending chat | `tests/test_api.py` |
| `test_API_edge_reject_without_reason_uses_default_reason` | edge case: empty reason | `tests/test_api.py` |

## 7. Risks
- Importing `copilot.api` must not read `.env`, create a real model or need an API key; keep `app = create_app()` lazy and test the read-only routes without a model.
- Resuming twice or approving after rejection could double-pay; the pending list is removed when the run finishes and the store's Python rules re-check eligibility, and tests assert only one refund.
- The CLI could regress when helpers move to `copilot/service.py`; run the complete existing test suite unchanged.
- `TestClient` needs `httpx`; add the dev dependency and verify CI (`uv sync --locked`) still passes without keys.
- Reject reasons may contain PII; the existing log_event masking must be verified through `GET /logs/summary` and log inspection in tests.
- Multiple pending refunds in one batch need one decision per action; map the single API decision to every pending action and return any next pause.
