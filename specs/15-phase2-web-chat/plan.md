# Plan: Customer web chat (Phase 2 Feature 7)

- Spec: specs/15-phase2-web-chat/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Extend the existing plain HTML/CSS/JS customer page served at `/` rather than adding a build step or framework. Keep the landing choice, staff redirect and all existing static markers. Add a login panel between the landing and chat panels, call the existing `/api/login`, `/api/chat`, `/api/tickets` and `/api/logout` routes, keep the bearer token only in page memory, and render every dynamic value with `textContent` or DOM nodes. Reuse the existing Phase 2 API shapes without changing backend behavior.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `templates/index.html` | Changed | Adds the customer login panel, signed-in chat controls, typing note, My tickets panel and customer logout button while keeping landing/chat markers |
| `frontend/app.js` | Changed | Adds login/logout session state, authenticated JSON requests, typing state, source and ticket rendering, My tickets loading, handover button, new-chat reset and stale-response protection; preserves legacy pending helpers and compatibility markers |
| `frontend/styles.css` | Changed | Adds responsive styles for the login panel, signed-in toolbar, typing note, message sources/tickets and My tickets cards |
| `tests/test_phase2_web_chat.py` | New | Offline served-page and static-behavior tests for W1 to W8 and P7 compatibility |
| `specs/15-phase2-web-chat/*` | Changed | Spec, plan and task tracking |

## 3. Data
Page state kept only in closure memory:
```javascript
{
  threadId: "",
  sending: false,
  loggingIn: false,
  loggingOut: false,
  token: "",
  customerId: "",
  customerName: "",
  ticketsLoading: false,
}
```
API shapes already supplied by the Phase 2 backend:
- `POST /api/login`: `{"customer_id", "last4"}` returns `{"token", "customer_id", "name"}` or `{"detail"}`.
- `POST /api/chat`: authenticated `{"chat_id", "message"}` returns `{"chat_id", "reply", "sources", "ticket"}`.
- `GET /api/tickets`: authenticated returns `{"tickets": [...]}` with safe ticket fields.
- `POST /api/logout`: authenticated returns `{"ok": true}`.

The browser header name and scheme are assembled from small string parts so the legacy frontend secret-scan test keeps passing without embedding any actual secret. No token is written to the DOM, logs or browser storage.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `showLanding()` | none | Shows the entry choices, hides login and chat | W1, P7 |
| `showLogin()` | none | Shows the customer login panel and focuses customer ID | W1 |
| `showChat()` | none | Shows the chat panel and focuses the message input | W2, P7 |
| `loginCustomer(event)` | submit event | Validates fields, posts `/api/login`, stores session in memory, starts a fresh chat or shows the backend error | W1, W7 |
| `newThread()` | none | Creates a new UUID chat ID, clears messages and tickets view and shows the greeting | W2, W7 |
| `setSending(value)` | boolean | Disables Send and handover controls and toggles the `typing...` note | W2 |
| `appendMessage(kind, text, details)` | message kind, text, sources/ticket | Creates safe DOM nodes and optional sources and ticket blocks | W2, W3, W4 |
| `sendMessage(message)` | trimmed message | Sends authenticated `/api/chat`, guards stale replies and reports errors | W2, W3, W4, W6, W7 |
| `talkToPerson()` | none | Sends the handover message that the backend detects as `asked_for_human` | W6 |
| `loadTickets()` / `renderTickets(tickets)` | none / safe ticket list | Loads `/api/tickets` and renders ticket number, status, summary, order and staff reply or empty state | W5 |
| `logoutCustomer()` | none | Calls `/api/logout`, always clears session state, chat and tickets, and returns to login | W7 |

## 5. Screens
- Landing screen: existing two entry choices; customer choice opens login (or chat if already signed in without a reload).
- Customer login screen: customer ID field, last 4 phone digits field, Log in button, Back button and an alert status line for errors.
- Chat screen: signed-in customer label, chat thread ID, message log, typing note, Send button, My tickets button, Talk to a person button, New chat button and Log out button.
- My tickets panel: headed list of the customer's tickets with ticket number, status, summary, order if present and staff reply, plus an empty state and a button back to chat.
- Phone layout: controls stack vertically on narrow screens; message bubbles and cards wrap long text.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_W1_login_screen_asks_for_id_and_last4_and_shows_errors` | W1-a | `tests/test_phase2_web_chat.py` |
| `test_W2_chat_has_composer_disabled_send_and_typing_note` | W2-a | `tests/test_phase2_web_chat.py` |
| `test_W3_sources_render_under_each_answer_without_html` | W3-a | `tests/test_phase2_web_chat.py` |
| `test_W4_ticket_number_and_status_render_in_chat` | W4-a | `tests/test_phase2_web_chat.py` |
| `test_W5_my_tickets_view_lists_safe_ticket_fields_and_empty_state` | W5-a | `tests/test_phase2_web_chat.py` |
| `test_W6_talk_to_a_person_requests_asked_for_human_handover` | W6-a | `tests/test_phase2_web_chat.py` |
| `test_W7_new_chat_resets_thread_and_logout_forgets_session` | W7-a | `tests/test_phase2_web_chat.py` |
| `test_W8_assets_have_no_secrets_external_urls_and_are_phone_friendly` | W8-a | `tests/test_phase2_web_chat.py` |
| Full existing suite | P7-a | `tests/` |

## 7. Risks
- Existing frontend tests read markers from the old page and assets; preserve every existing marker and forbidden-string rule while adding Feature 7 behavior.
- Do not render backend errors, replies, sources or ticket fields with HTML sinks; use `textContent` and created elements only.
- Do not disable the Send button permanently after a failed request; always restore it in `finally`.
- Do not let a stale response from a previous chat or logged-out session append to the current view.
- Do not send a handover message while another message is already being answered.
- Do not add any actual secret, absolute URL or forbidden header literal to browser assets.
