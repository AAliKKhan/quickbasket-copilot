# Tasks: Backend API (bonus)

- Spec: specs/06-backend-api/spec.md
- Plan: specs/06-backend-api/plan.md

> Tick each task only after its test passes. Every task names the rule(s) it serves.

## 1. Setup
- [ ] T1 Add `fastapi` and `uvicorn` runtime dependencies and dev `httpx`; update `pyproject.toml` and `uv.lock` (API6-b)
- [ ] T2 Add `tests/test_api.py` with TestClient fixtures using `ScriptedChatModel`, a temporary log path and `Store(today="2026-12-21")` (API6, API6-a)

## 2. Shared service
- [ ] T3 Extract `APOLOGY`, tool-step formatting, interrupt extraction and `collect_stream` from `copilot/cli.py` into `copilot/service.py`; keep all existing tests passing (API6-b)
- [ ] T4 Add `ChatService` with one built agent, per-thread locks, `chat(thread_id, message)` and `_run`, returning reply responses with the documented fields (API1, API1-a)
- [ ] T5 Add per-thread pending approval storage, `_pending_payload` with order/SKU/reason/amount, and return the waiting-refund response when the run pauses (API1-c)
- [ ] T6 Add exception handling that logs the error and apology and returns `APOLOGY` without breaking later turns (API1, edge case)
- [ ] T7 Test single-thread chat reply, logs and summary via a running API test (API1-a)
- [ ] T8 Test guardrail block before any model call, block logging and the three-block ticket; test PII masking still applies (API1-b)
- [ ] T9 Test refund pause response details and that no refund is paid before approval (API1-c)
- [ ] T10 Test separate `thread_id` memory and per-thread log ids (API1-d)

## 3. Approval
- [ ] T11 Add decision normalization, `approve` resume with `Command(resume={"decisions": [...]})`, approve/reject decision mapping and default rejection reason (API2, edge case)
- [ ] T12 Test approve resumes the scripted chat, pays one refund, lists it once and logs/counts the approval (API2-a)
- [ ] T13 Test reject resumes with its reason, pays nothing, lists no refund and logs/counts the rejection; test blank reason default and PII masking (API2-b, edge case)
- [ ] T14 Test invalid decisions return 400 and approve without a pending refund returns 409 without side effects (API2-c)
- [ ] T15 Test `/chat` while the same thread has a waiting approval returns 409, and the batch decision applies to every waiting action in order (API2, edge case)

## 4. HTTP routes
- [ ] T16 Add `copilot/api.py` with lazy backend, Pydantic request models and `create_app(model=None, store=None, log_path=...)`, plus module `app` (API1, API2, API6)
- [ ] T17 Implement `POST /chat` and `POST /approve` with 400/409/503 error mapping (API1, API2)
- [ ] T18 Implement `GET /tickets` and test empty then listed tool-created tickets (API3, API3-a)
- [ ] T19 Implement `GET /refunds` and test it lists only paid refunds after approve/reject (API4, API4-a)
- [ ] T20 Implement `GET /logs/summary` with the existing summary shape and all-zero missing-file summary (API5, API5-a)
- [ ] T21 Test read-only endpoints with a store/log path and no model or key, and lazy service creation on first chat (API6-a)
- [ ] T22 Test broken model returns apology, logs the error, and a following turn works (API1, edge case)
- [ ] T23 Test a broken tool keeps the chat going and logs tool call `ok` false plus error through the API flow (API1, edge case)

## 5. Finish
- [ ] T24 Run `uv run pytest -q` and confirm the complete old and new suite passes (API6-b)
- [ ] T25 Tick `Bonus: backend (FastAPI)` in `README.md` and document the API endpoints and local run command (API1 to API5)
- [ ] T26 Mark `specs/06-backend-api/spec.md` Status Done, commit, push branch, open PR and merge after CI is green (AGENTS.md)
