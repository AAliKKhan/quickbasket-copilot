# Plan: Staff-only panel authentication

- Spec: specs/10-staff-auth/spec.md
- Branch: `feature/staff-auth`

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Split the single tabbed page into three pages: public chat at `/`, login at `/staff/login`, and protected staff panel at `/staff`. Keep HTML templates outside the public static directory so the staff markup cannot be downloaded directly. Add a standard-library auth module that hashes admin-configured passwords with PBKDF2, issues HMAC-signed expiring session cookies, and fails closed when configuration is missing. Protect the four staff API routes with a FastAPI dependency and make the staff browser script redirect to login on 401.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/auth.py` | New | PBKDF2 password hashing/verification, environment loading, signed session creation/verification, `hash-password` CLI. |
| `copilot/api.py` | Changed | Login/logout/me routes, protected staff page route, staff dependency, protected staff APIs, serve HTML from templates while keeping static assets under `/static`. |
| `frontend/app.js` | Changed | Chat-only browser script; removes staff panel logic and tab switching. |
| `frontend/staff.js` | New | Staff panel refresh/polling, pending-refund loading, approve/reject, logout, 401 redirect to login. |
| `frontend/login.js` | New | Login form validation, relative `POST /auth/login`, success redirect to `/staff`, friendly errors. |
| `frontend/styles.css` | Changed | Styles for login page, staff page and public chat page; preserves responsive/accessibility rules. |
| `frontend/index.html` | Deleted | Chat HTML moves to `templates/index.html`. |
| `templates/index.html` | New | Public chat-only page with no staff panel or tabs. |
| `templates/login.html` | New | Staff login page with labelled username/password fields and error/status line. |
| `templates/staff.html` | New | Protected staff panel page with Logout and no chat composer. |
| `tests/test_staff_auth.py` | New | Auth unit, API protection, page separation, login/logout/session, static exposure and frontend marker tests. |
| `tests/test_frontend.py` | Changed | Checks public chat-only page, login page, protected staff page, and static asset safety. |
| `tests/test_api.py` | Changed | Test client logs in as a test staff member before calling protected staff endpoints; chat tests stay public. |
| `.env.example` | Changed | Documents `STAFF_ACCOUNTS` and `SESSION_SECRET` placeholders with no real secrets. |
| `README.md` | Changed | Documents staff login, password hash command, environment setup, routes and deployment variables. |
| `specs/10-staff-auth/tasks.md` | Changed | Ticks tasks as their checks pass. |
| `specs/10-staff-auth/spec.md` | Changed | Status moves Draft → Checked → Done with change log. |

## 3. Data
- Environment `STAFF_ACCOUNTS`: JSON object mapping usernames to PBKDF2 hash strings:
  ```json
  {"admin": "pbkdf2_sha256$600000$c2FsdA$hashedvalue"}
  ```
- Environment `SESSION_SECRET`: at least 32 characters, generated with a cryptographically secure random source.
- Session cookie `staff_session`: signed token payload:
  ```json
  {"sub": "admin", "exp": 1797700000}
  ```
  Encoded as `base64url(payload).base64url(HMAC_SHA256(payload, SESSION_SECRET))`.
- In-memory test auth instance: `StaffAuth(accounts={"staff": hash_password("...")}, session_secret="...")`.
- No persistent sessions, no plaintext passwords and no auth data in logs.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `hash_password(password)` | non-empty password text | `pbkdf2_sha256$iterations$salt$hash` string | AUTH2 |
| `verify_password(password, encoded)` | password text, stored hash | boolean, constant-time hash comparison | AUTH2-a, AUTH2-b |
| `StaffAuth.from_env(environ=None)` | environment mapping | configured `StaffAuth` or unconfigured locked instance | AUTH2, AUTH2-a |
| `StaffAuth.verify_credentials(username, password)` | username, password | username when valid, else `None` | AUTH2-b, AUTH2-c |
| `StaffAuth.issue_session(username, now=None)` | username, optional timestamp | signed token string | AUTH2-b |
| `StaffAuth.verify_session(token, now=None)` | cookie token, optional timestamp | username when signature and expiry valid, else `None` | AUTH2-c |
| `require_staff(request)` | FastAPI request | username or 401/503 response | AUTH3 |
| `POST /auth/login` | JSON `{username, password}` | `{username}` and session cookie, or generic 401/503 | AUTH2-b |
| `POST /auth/logout` | request cookie | `{ok: true}` and cleared cookie | AUTH2-c |
| `GET /auth/me` | request cookie | `{username}` or 401 | AUTH2-b |
| `GET /staff` | request cookie | staff HTML or redirect to `/staff/login` | AUTH1-a, AUTH1-b |
| `GET /staff/login` | request cookie | login HTML, or redirect to `/staff` when signed in | AUTH1-a |
| `GET /pending-refunds` | valid staff cookie | list of waiting refund actions including `thread_id`; 401 without session | AUTH4-d |
| `ChatService.list_pending_refunds()` | none | snapshot of pending refund actions with thread IDs | AUTH4-d |
| `POST /approve`, `GET /tickets`, `GET /refunds`, `GET /logs/summary` | valid staff cookie | existing responses; 401 without session | AUTH3, AUTH3-b |
| `python -m copilot.auth hash-password` | interactive password twice | one environment-ready hash to stdout | AUTH2 |

## 5. Screens
- Public chat `/`: header, chat thread bar with New chat, message log, labelled message box and Send button. No staff sections and no Chat/Staff tabs. Same error, pending-approval and in-flight behavior as before.
- Staff login `/staff/login`: labelled Username and Password inputs, Sign in button, generic error/status line. Empty fields show a local validation message; valid login goes to `/staff`; already signed-in staff go directly to `/staff`.
- Staff panel `/staff`: header with signed-in username, Logout button, Refresh, waiting refunds with Approve/Reject and rejection reason, tickets, paid refunds and log summary. Refresh on load, after decisions, on Refresh and every three seconds. 401 hides/redirects to login. No chat composer.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_AUTH1a_public_chat_page_has_no_staff_panel_or_tabs` | AUTH1, AUTH1-c | `tests/test_staff_auth.py` |
| `test_AUTH1b_staff_page_redirects_without_session_and_shows_when_signed_in` | AUTH1-a | `tests/test_staff_auth.py` |
| `test_AUTH1c_staff_html_is_not_served_as_public_static` | AUTH1-b | `tests/test_staff_auth.py` |
| `test_AUTH2a_staff_accounts_are_hashed_and_config_fails_closed` | AUTH2, AUTH2-a | `tests/test_staff_auth.py` |
| `test_AUTH2b_login_sets_cookie_and_invalid_credentials_are_generic` | AUTH2-b, AUTH2-c | `tests/test_staff_auth.py` |
| `test_AUTH2c_logout_tampered_and_expired_sessions_are_rejected` | AUTH2-c | `tests/test_staff_auth.py` |
| `test_AUTH3a_staff_apis_require_a_valid_session` | AUTH3, AUTH3-a | `tests/test_staff_auth.py` |
| `test_AUTH3b_staff_apis_work_after_login` | AUTH3-b | `tests/test_staff_auth.py` |
| `test_AUTH3c_chat_stays_public_without_staff_session` | AUTH3-a | `tests/test_staff_auth.py` |
| `test_AUTH4a_staff_page_contains_panel_only_and_logout` | AUTH4 | `tests/test_staff_auth.py` |
| `test_AUTH4b_browser_assets_are_relative_safe_and_text_only` | AUTH4-a | `tests/test_staff_auth.py`, `tests/test_frontend.py` |
| `test_AUTH4c_login_script_validates_and_posts_to_auth_login` | AUTH4-a, AUTH4-c | `tests/test_staff_auth.py` |
| `test_AUTH4d_pending_refunds_are_listed_only_to_staff` | AUTH4-d | `tests/test_staff_auth.py` |
| Existing frontend tests updated for separated views | AUTH1, AUTH4, AUTH4-b | `tests/test_frontend.py` |
| Existing API tests use authenticated client for staff routes | AUTH5, AUTH3-b | `tests/test_api.py` |

## 7. Risks
- Protected staff HTML could leak if `frontend/` still serves it under `/static`; keep HTML in `templates/` and scan static responses.
- Missing `SESSION_SECRET` or malformed `STAFF_ACCOUNTS` could accidentally disable auth; unconfigured auth must deny access and tests must cover it.
- Cookie flags could break local HTTP testing or fail to set `Secure` on HTTPS; derive Secure from request scheme/environment and test cookie attributes.
- Existing API tests will fail when staff routes become protected; update the shared test client to sign in rather than weakening route protection.
- Splitting JS can break staff polling or chat behavior; keep public chat tests and staff marker tests, then run the whole suite.
- `staff.html` or `login.html` links could accidentally use absolute URLs or unsafe HTML sinks; retain the existing static security scan across all browser assets.
- Password hashing iterations must stay reasonable for tests and login latency; use a production-grade PBKDF2 iteration count and verify tests still complete quickly.
