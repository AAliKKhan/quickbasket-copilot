# Spec: Staff-only panel authentication

- Feature: 10 Staff authentication
- Status: Done
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket customers must be able to use the support chat without seeing staff tools. Staff must have a separate panel that only registered staff members can open after signing in with an admin-configured account. This keeps refund decisions, tickets, paid refunds and log counts away from the public chat page.

## 2. User stories
- As a customer, I want a chat page that shows only the copilot conversation, so that staff controls and store operations are not mixed into my chat.
- As a registered staff member, I want to sign in with my username and password, so that I can open the staff panel and approve or reject refunds.
- As a QuickBasket administrator, I want staff accounts configured only on the server with hashed passwords, so that no public visitor can register and no plaintext password is stored in the project.
- As the project owner, I want unauthenticated visitors blocked from staff pages and staff data, so that private store information does not leak.

## 3. Rules
- AUTH1: The public chat page stays available at `/` with the existing chat features, but it contains no staff panel sections and no chat/staff tabs. The staff panel lives on its own page at `/staff`.
- AUTH1-a: An unauthenticated request to `/staff` redirects to `/staff/login`, and the staff page content is not returned. A signed-in staff member visiting `/staff/login` is redirected to `/staff`.
- AUTH1-b: The staff page cannot be fetched as a public static file; only the dedicated staff route may return it after the session check.
- AUTH2: Staff accounts are configured by an administrator in server environment settings as usernames mapped to password hashes. There is no public staff sign-up, no default password and no plaintext password in source or browser code.
- AUTH2-a: If staff authentication is not configured, staff login and every staff-only route fail closed with an unavailable or unauthorized response instead of allowing access.
- AUTH2-b: A login request with a configured username and matching password starts a signed, expiring session and sets it in an HttpOnly, SameSite-Lax cookie that is Secure over HTTPS. Invalid credentials return a generic error without revealing whether the username exists.
- AUTH2-c: A logout request clears the staff session and returns the browser to the login page. Tampered, expired or missing session cookies are rejected.
- AUTH3: The staff operations `POST /approve`, `GET /tickets`, `GET /refunds` and `GET /logs/summary` require a valid staff session. Unauthenticated or invalid sessions return 401 and perform no action.
- AUTH3-a: `GET /` and `POST /chat` remain public and keep their existing behaviour. The chat endpoint must not expose staff-only data.
- AUTH4: The staff page keeps the existing staff panel behaviour only: waiting refunds with Approve and Reject controls and rejection reason, tickets, paid refunds, log summary, Refresh, three-second polling, and a Logout control. It has no customer chat composer.
- AUTH4-a: When any staff request receives 401, the browser stops showing staff data and redirects to `/staff/login`. All browser requests remain same-origin relative paths, render dynamic text safely, and contain no API key, session secret, external URL or CDN dependency.
- AUTH4-d: The staff waiting-refunds list is loaded from a staff-authenticated endpoint that lists refund requests currently waiting for a decision, including their thread IDs, so staff can review them from the separate staff page. The list is empty when nothing is waiting and updates after each decision.
- AUTH4-b: Login and staff pages work on desktop and narrow screens, have labelled controls, visible focus styles and readable contrast, with no build step.
- AUTH5: Existing chat guardrails, refund approval rules, logs, API payloads and tests remain valid. Staff API tests authenticate as a test staff member; no security or guardrail test is weakened.

## 4. Acceptance criteria
- AUTH1-a: Given an unauthenticated visitor, when they request `/staff`, then the response redirects to `/staff/login` and does not include staff panel content; given a signed-in staff member, when they request `/staff`, then they receive the staff page.
- AUTH4-d: Given a refund is waiting for approval, when signed-in staff load or refresh `/staff`, then the waiting list shows it with its thread ID and Approve/Reject controls; when no refund is waiting, the list is empty; without a staff session the pending-list endpoint returns 401.
- AUTH1-b: Given any visitor, when they request a static path for the staff HTML page, then the response is not found or otherwise does not expose the protected page.
- AUTH1-c: Given the public chat page at `/`, when inspected, then it has the chat form and no staff panel, staff endpoints controls, or chat/staff tab navigation.
- AUTH2-a: Given configured hashed staff accounts, when the correct password is verified, then it succeeds; when a wrong password is verified, then it fails; given no authentication configuration, when staff login is attempted, then access is refused.
- AUTH2-b: Given valid credentials, when staff logs in, then a signed session cookie with HttpOnly and SameSite=Lax is set and `/auth/me` returns the staff username; given wrong credentials, when staff logs in, then the response is 401 with the same generic message for unknown user and wrong password.
- AUTH2-c: Given a signed-in staff member, when they log out, then the cookie is cleared and protected routes return 401; given a tampered or expired cookie, then protected routes return 401.
- AUTH3-a: Given no valid staff session, when a caller requests `/approve`, `/tickets`, `/refunds` or `/logs/summary`, then each returns 401 and no refund decision or list data is returned.
- AUTH3-b: Given a valid staff session, when the staff page calls `/tickets`, `/refunds`, `/logs/summary` and `/approve`, then the existing JSON payloads and behaviour are returned.
- AUTH3-c: Given no staff session, when a caller uses `/` or `POST /chat`, then the public chat still works without authentication.
- AUTH4-a: Given the protected staff page, when loaded, then it contains the staff panel sections and Logout, and no chat composer; given a 401 during refresh, then the browser redirects to `/staff/login`.
- AUTH4-b: Given the browser assets, when scanned by static tests, then they use only relative same-origin paths, contain no secrets or external hosts, and use text-only rendering.
- AUTH4-c: Given the login page, when submitted with empty fields, then it shows a friendly validation message without sending an empty login request; given valid fields, then it calls relative `POST /auth/login` and navigates to `/staff` on success.
- AUTH5: Given the full suite, when `uv run pytest -q` runs, then all existing and new tests pass without calling a real model or needing `.env`.

## 5. Edge cases
- Repeated failed logins return the same generic invalid-credentials message.
- Missing username, missing password, whitespace-only values and unknown usernames are rejected.
- A staff account configured with a malformed hash is ignored or treated as invalid, never compared in plaintext.
- Missing or too-short `SESSION_SECRET` makes staff authentication unavailable rather than using a guessable default.
- The session expires after a bounded lifetime, and a cookie signed with a different secret is rejected.
- A logged-out browser that presses Back may still see cached markup, but every staff API call returns 401 and the page redirects to login.
- Multiple staff accounts can exist; each login is identified by its username in `/auth/me` and in audit-free display only. No new persistent database is required.
- Local HTTP development still works without Secure cookies, while HTTPS or Vercel deployments set Secure.
- Existing API tests run through a test-only staff session helper; production defaults remain locked down.

## 6. Not included
- No self-service registration, password reset, email verification, roles/permissions or user management UI.
- No database or persistent session store; sessions are stateless signed cookies and accounts come from server environment configuration.
- No change to the copilot model, guardrails, refund rules, store data, log format or chat response payloads.
- No new third-party authentication provider, package, CDN or frontend framework.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Why are chat and staff panel on the same page? | Customers should use the chatbot, but only registered staff members should see the staff panel. |
| How should staff accounts be created and stored? | Admin-configured accounts; no public sign-up; password hashes stored in server environment configuration. |

## 8. Change log
- v1 (2026-12-19): first staff authentication and page-separation spec.
- v2 (2026-12-19): implemented and verified; all staff-auth, frontend, API and regression tests pass.
- v3 (2026-12-19): clarified that the separate staff page loads waiting refunds from a protected pending-refund list endpoint.
