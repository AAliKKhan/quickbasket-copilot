# Tasks: Landing entry for customers and staff

- Plan: specs/11-landing-entry/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (ENTRY1, ENTRY1-d, ENTRY1-e): Add landing markup, hidden-by-default chat panel, accessible customer/staff controls and back control in `templates/index.html`; add landing styles and responsive rules in `frontend/styles.css` | Files: `templates/index.html`, `frontend/styles.css`, `tests/test_frontend.py` | Done when: landing tests are written first, then pass, and existing chat markers remain present.
- [ ] 2 (ENTRY1-a, ENTRY1-b): Wire customer entry, staff link and back control view toggling with focus management in `frontend/app.js` | Files: `frontend/app.js`, `tests/test_frontend.py` | Done when: static JS tests pass and chat behavior is unchanged.
- [ ] 3 (ENTRY1-c, ENTRY1-f): Run full test suite and verify staff route redirect/login/panel behavior and static asset safety | Files: `tests/test_frontend.py`, `specs/11-landing-entry/spec.md`, `specs/11-landing-entry/tasks.md` | Done when: all tests pass with no weakened security tests.
