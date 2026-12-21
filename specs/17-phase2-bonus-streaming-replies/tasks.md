# Tasks: Streaming replies bonus (Phase 2)

- Plan: specs/17-phase2-bonus-streaming-replies/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (S1-S6): Add failing offline tests for the SSE endpoint, shared safe result, precheck errors, ticket footer, fallbacks and guardrail rewrite; implement streaming endpoint and shared chat turn in `copilot/api.py` | Files: `tests/test_phase2_streaming_bonus.py`, `copilot/api.py` | Done when: all backend streaming tests pass and existing API tests stay green
- [ ] 2 (S7-S9): Add failing frontend tests for incremental single-bubble rendering, safe DOM updates, stale-stream guards and JSON fallback; implement streaming consumption in `frontend/app.js` | Files: `tests/test_phase2_streaming_bonus.py`, `frontend/app.js` | Done when: frontend streaming tests pass and existing frontend tests stay green
- [ ] 3 (P8): Run the full offline suite and verify no unrelated dirty files or secrets are staged | Files: `tests/` | Done when: `uv run pytest` passes completely
- [ ] Last: tick passing tasks and set spec status to Done when green | Files: `specs/17-phase2-bonus-streaming-replies/*` | Done when: all tests pass and docs are complete
