# Tasks: Streaming loading experience (Phase 2)

- Plan: specs/22-phase2-streaming-loading/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (SL1, SL2): Add failing tests for the accessible animated loading indicator and its reduced-motion behavior. | Files: `tests/test_phase2_streaming_loading.py`, `templates/index.html`, `frontend/styles.css` | Done when: the new tests fail for the missing loading animation.
- [x] 2 (SL3-SL5): Add failing frontend tests for hiding the loading indicator on the first delta, one safe assistant bubble, and cleanup on failure, fallback, new chat and logout. | Files: `tests/test_phase2_streaming_loading.py`, `frontend/app.js` | Done when: the new tests fail for the missing cleanup and safe DOM behavior.
- [x] 3 (SL6, SL7): Add failing backend tests for visibly progressive fragments whose join equals the final safe reply. | Files: `tests/test_phase2_streaming_loading.py`, `copilot/api.py` | Done when: the new tests fail for the current fragment timing and pass after tuning.
- [x] 4 (SL1-SL7): Implement the animated loading indicator, first-delta replacement, cleanup and tuned safe streaming. | Files: `templates/index.html`, `frontend/styles.css`, `frontend/app.js`, `copilot/api.py` | Done when: all new and existing streaming tests pass.
- [x] Last (SL8): Run the full offline suite, mark the spec Done, commit tests and code, and leave only the pre-existing unrelated dirty file. | Files: `tests/`, `specs/22-phase2-streaming-loading/*` | Done when: `LANGSMITH_TRACING=false uv run pytest -q` passes and git status is clean apart from `specs/01-store-tools/plan.md`.
