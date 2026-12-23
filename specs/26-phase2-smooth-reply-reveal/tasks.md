# Tasks: Smooth customer reply reveal (Phase 2)

- Plan: specs/26-phase2-smooth-reply-reveal/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (RV1-RV6): Add failing static tests for paced safe reveal, deferred done details, cleanup guards, unchanged backend contract and safe frontend. | Files: `tests/test_phase2_smooth_reply_reveal.py`, `frontend/app.js` | Done when: the new reveal tests fail for the missing queue and timer controls.
- [x] 2 (RV1-RV5): Implement safe paced reveal, deferred done rendering, wait/cancel cleanup and guards in the customer send flow. | Files: `frontend/app.js` | Done when: all new tests pass.
- [ ] 3 (RV6): Run the full offline suite, mark the spec Done, commit tests and code, push/deploy, and verify live. | Files: `tests/`, `specs/26-phase2-smooth-reply-reveal/*` | Done when: `LANGSMITH_TRACING=false uv run pytest -q` passes and only `specs/01-store-tools/plan.md` remains dirty.
