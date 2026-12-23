# Tasks: Visible streaming cadence (Phase 2)

- Plan: specs/25-phase2-streaming-cadence/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (SC1-SC3): Add failing tests for smaller safe fragments, bounded total pacing and unchanged async stream contract. | Files: `tests/test_phase2_streaming_cadence.py`, `copilot/api.py` | Done when: the new fragment-size test fails for the current target.
- [x] 2 (SC1-SC3): Reduce the safe fragment target while keeping the stream pause, event format and anti-buffering headers unchanged. | Files: `copilot/api.py` | Done when: all new tests pass.
- [x] 3 (SC4): Run the full offline suite, mark the spec Done, commit tests and code, and leave only the pre-existing unrelated dirty file. | Files: `tests/`, `specs/25-phase2-streaming-cadence/*` | Done when: `LANGSMITH_TRACING=false uv run pytest -q` passes and git status is clean apart from `specs/01-store-tools/plan.md`.
