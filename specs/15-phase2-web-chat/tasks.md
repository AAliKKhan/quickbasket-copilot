# Tasks: Customer web chat (Phase 2 Feature 7)

- Plan: specs/15-phase2-web-chat/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (W1, W2, W7): Add offline frontend tests for the customer login panel, fields, error alert, chat composer, disabled Send working state, "typing..." note and logout/new-chat markers | Files: `tests/test_phase2_web_chat.py` | Done when: the new tests fail before implementation
- [ ] 2 (W2, W7): Add login/logout session state, authenticated JSON requests, typed message flow, typing state, new-chat reset and stale-response guard in the customer page | Files: `templates/index.html`, `frontend/app.js` | Done when: login/chat state tests pass and existing landing/frontend markers remain
- [ ] 3 (W3, W4): Add tests and safe rendering for sources under answers and ticket number/status blocks, including fallback and empty-source cases | Files: `tests/test_phase2_web_chat.py`, `frontend/app.js` | Done when: source and ticket rendering tests pass
- [ ] 4 (W5): Add tests and the My tickets view that loads authenticated `/api/tickets` and renders only ticket number, status, summary, order and staff reply with empty states | Files: `tests/test_phase2_web_chat.py`, `templates/index.html`, `frontend/app.js` | Done when: My tickets tests pass
- [ ] 5 (W6): Add tests and the Talk to a person control that sends a handover message yielding reason `asked_for_human`, respecting busy state | Files: `tests/test_phase2_web_chat.py`, `templates/index.html`, `frontend/app.js` | Done when: handover UI tests pass
- [ ] 6 (W1, W2, W3, W4, W5, W6, W7, W8): Add responsive/accessibility styles and asset safety tests, then run the full suite | Files: `frontend/styles.css`, `tests/test_phase2_web_chat.py` | Done when: all new and existing tests pass offline and no secrets or unsafe sinks are present
- [ ] Last: tick only passing checks, set spec status to Done when green | Files: `specs/15-phase2-web-chat/*` | Done when: the full suite passes unchanged
