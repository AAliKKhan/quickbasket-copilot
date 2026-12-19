# Tasks: Staff authentication

- Plan: specs/10-staff-auth/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (AUTH2, AUTH2-a, AUTH2-b, AUTH2-c): Add auth unit tests, then implement PBKDF2 hashing, credential verification, signed expiring sessions and env loading in `copilot/auth.py`; add `hash-password` CLI | Files: `tests/test_staff_auth.py`, `copilot/auth.py` | Done when: auth unit tests pass and unconfigured/malformed settings fail closed.
- [x] 2 (AUTH2, AUTH2-b, AUTH2-c, AUTH3): Add API auth tests, then implement `/auth/login`, `/auth/logout`, `/auth/me`, cookie flags, staff dependency and protected staff routes in `copilot/api.py` | Files: `tests/test_staff_auth.py`, `copilot/api.py` | Done when: unauthenticated staff routes return 401, valid login works and logout/tampered/expired cookies are rejected.
- [x] 3 (AUTH1, AUTH1-a, AUTH1-b, AUTH1-c): Add page-separation tests, move HTML to protected templates, split public chat from staff panel, and add redirecting `/staff` and `/staff/login` routes | Files: `tests/test_staff_auth.py`, `tests/test_frontend.py`, `templates/*.html`, `frontend/*`, `copilot/api.py` | Done when: `/` has chat only, unauthenticated `/staff` redirects to login, signed-in `/staff` shows the panel, and protected HTML is not under `/static`.
- [x] 4 (AUTH4, AUTH4-a, AUTH4-b, AUTH4-c): Implement chat-only JS, login JS validation and relative login POST, staff panel JS with Logout and 401 redirect, and responsive accessible CSS | Files: `frontend/app.js`, `frontend/login.js`, `frontend/staff.js`, `frontend/styles.css` | Done when: frontend tests pass and browser assets have no secrets, external URLs or unsafe HTML sinks.
- [x] 5 (AUTH5): Update shared API tests to sign in a test staff member, retain guardrail and refund assertions, then run the full suite | Files: `tests/test_api.py` | Done when: all old and new tests pass with staff routes protected.
- [x] 6 (AUTH2): Document `STAFF_ACCOUNTS`, `SESSION_SECRET`, password hashing command, routes and Vercel setup in `.env.example` and `README.md` | Files: `.env.example`, `README.md` | Done when: docs contain placeholders only and no real secrets.
- [ ] 7 (AUTH5): Run final `uv run pytest -q`, update spec status/change log, and verify no sensitive files are tracked | Files: `specs/10-staff-auth/spec.md`, `specs/10-staff-auth/tasks.md` | Done when: all tests are green and working tree is ready to commit.
