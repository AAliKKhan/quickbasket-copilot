# Tasks: Customer interface polish (Phase 2)

- Plan: specs/24-phase2-customer-ui-polish/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (UI1-UI7): Add failing static tests for the entry icons, login badge, chat status pill, composer hint, refined styling markers, mobile rules and reduced-motion behavior. | Files: `tests/test_phase2_ui_polish.py`, `templates/index.html`, `frontend/styles.css` | Done when: the new tests fail for the missing polish markup and styles.
- [ ] 2 (UI1-UI7): Implement the customer flow visual refresh across entry, login, chat, tickets, motion and mobile layouts. | Files: `templates/index.html`, `frontend/styles.css` | Done when: all new UI tests pass.
- [ ] 3 (UI8): Run the full offline suite, mark the spec Done, commit tests and code, and leave only the pre-existing unrelated dirty file. | Files: `tests/`, `specs/24-phase2-customer-ui-polish/*` | Done when: `LANGSMITH_TRACING=false uv run pytest -q` passes and git status is clean apart from `specs/01-store-tools/plan.md`.
