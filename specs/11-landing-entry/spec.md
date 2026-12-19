# Spec: Landing entry for customers and staff

- Feature: 11 Landing entry
- Status: Done
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Visitors who open the home page should first choose who they are. A customer goes straight into the copilot chat, while a staff member goes through staff login and then sees the staff panel. This makes the public entry point clear and keeps staff-only areas behind authentication.

## 2. User stories
- As a customer, I want one clear choice on the home page that opens the copilot chat, so that I can start asking for help without seeing staff tools.
- As a staff member, I want a clear staff choice on the home page that takes me to login and then the staff panel, so that I can reach the work tools securely.
- As a returning visitor, I want to be able to go back to the choice screen without losing my place, so that I can switch between customer and staff entry points.

## 3. Rules
- ENTRY1: The home page at `/` opens on a landing screen with exactly two clear entry choices: one for normal customers and one for staff. No chat form or staff tools are visible before a choice is made.
- ENTRY1-a: Choosing the customer option reveals the existing customer chat in place on `/`, starts or keeps the current chat thread and focuses the message input. A back control returns to the landing screen without exposing staff data.
- ENTRY1-b: Choosing the staff option navigates to `/staff`. An unauthenticated visitor is taken to `/staff/login`, and after signing in the existing redirect opens `/staff` with the staff panel.
- ENTRY1-c: The existing public chat and staff-auth contracts do not change: `/` and `POST /chat` stay public, staff pages and staff data stay protected, and the landing screen never contains staff panel sections or controls.
- ENTRY1-d: The landing choices are accessible and responsive: real keyboard-focusable controls with clear labels, visible focus styles, readable contrast, and stacked full-width actions on narrow screens. All browser behaviour remains same-origin with no secrets, external URLs or unsafe HTML rendering.

## 4. Acceptance criteria
- ENTRY1-a: Given the home page loads, when no choice has been made, then the landing screen is visible with one customer choice and one staff choice, and the chat panel is hidden.
- ENTRY1-b: Given the landing screen, when the customer choice is activated, then the landing screen is hidden, the existing chat panel is shown and focused, and the existing chat request behaviour still works; when the back control is activated, then the landing screen is shown again and the chat is hidden.
- ENTRY1-c: Given the landing screen, when the staff choice is activated, then the browser requests `/staff`; without a staff session the server redirects to `/staff/login`, and with a valid session it shows the staff panel.
- ENTRY1-d: Given the public `GET /` page, when inspected, then the existing chat markers remain present for compatibility, no staff panel or staff script is present, and no staff controls or staff data appear before a choice.
- ENTRY1-e: Given the browser assets, when checked, then the landing controls have accessible labels, the styles include narrow-screen stacking and focus-visible rules, and no forbidden secrets, external hosts or HTML sinks are added.
- ENTRY1-f: Given the full suite, when the tests run, then all existing staff-auth, frontend, API, guardrail and refund tests still pass without calling a real model or needing `.env`.

## 5. Edge cases
- If the browser already loaded `/` and the chat thread has messages, choosing staff and returning does not require deleting the thread; choosing customer again continues the same in-page chat.
- A logged-in staff member choosing the staff option goes directly to `/staff` because the existing server redirect handles the session.
- A browser with JavaScript disabled cannot reveal the chat; the landing screen still shows both choices and the staff link still navigates to `/staff`.
- The entry screen must not rely on the staff panel's data or session state, and must not load staff scripts or login scripts.

## 6. Not included
- No new authentication flow, roles, registration or password reset.
- No change to chat responses, guardrails, refund approval rules, store data, logs or staff panel behaviour.
- No new frontend framework, build step, package, CDN or external asset.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| What should `/` show first? | A screen with two buttons: one for a normal user to open the chat and one for staff to log in and open the panel. |
| Should staff go straight to the panel? | No: staff should be asked to log in first; after login they see the staff panel. |

## 8. Change log
- v1 (2026-12-19): first landing-entry spec based on the client request.
- v2 (2026-12-19): implemented and verified; landing screen, customer chat reveal/back control and staff login link covered by the full test suite.
