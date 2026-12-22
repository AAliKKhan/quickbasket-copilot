# Tasks: Chat resilience, clean UI and real streaming (Phase 2)

- Plan: specs/23-phase2-chat-resilience-and-streaming/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (CR1-CR4): Add failing backend tests for the HttpOnly customer cookie, cookie auth, bearer precedence, session endpoint and logout cleanup. | Files: `tests/test_phase2_chat_resilience_and_streaming.py`, `copilot/api.py` | Done when: the new auth tests fail for the missing cookie/session behavior.
- [x] 2 (CR5, CR6, CR7): Add failing frontend/UI tests for automatic session restore, hidden UUID, quick prompts and polished chat markers. | Files: `tests/test_phase2_chat_resilience_and_streaming.py`, `frontend/app.js`, `templates/index.html`, `frontend/styles.css` | Done when: the new UI/session tests fail for the missing behavior.
- [x] 3 (CR8, CR9): Add failing streaming tests for keep-alive comments, async paced fragments and anti-buffering headers. | Files: `tests/test_phase2_chat_resilience_and_streaming.py`, `copilot/api.py` | Done when: the new streaming tests fail for the sync generator and missing headers.
- [x] 4 (CR1-CR9): Implement cookie session support, session restore, hidden UUID, polished chat UI with quick prompts, and async keep-alive streaming. | Files: `copilot/api.py`, `frontend/app.js`, `templates/index.html`, `frontend/styles.css` | Done when: all new tests pass.
- [x] Last (CR10): Run the full offline suite, mark the spec Done, commit tests and code, and leave only the pre-existing unrelated dirty file. | Files: `tests/`, `specs/23-phase2-chat-resilience-and-streaming/*` | Done when: `LANGSMITH_TRACING=false uv run pytest -q` passes and git status is clean apart from `specs/01-store-tools/plan.md`.
