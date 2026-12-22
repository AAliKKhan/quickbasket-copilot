# Plan: Chat resilience, clean UI and real streaming (Phase 2)

- Spec: specs/23-phase2-chat-resilience-and-streaming/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Add a secure customer session cookie alongside the existing bearer token. The cookie carries the same session token, is HttpOnly and SameSite=Lax, and is accepted only when no Authorization bearer token is present. A new session endpoint lets the page restore customer identity and the latest saved conversation on load. Hide the internal chat UUID while keeping the hidden marker, restyle the chat screen and add quick-prompt buttons that only fill the input. Finally convert the SSE generator to an async generator that runs the guarded reply work in a worker thread, emits keep-alive comments while waiting, pauses with `asyncio.sleep` between safe fragments, and sends anti-buffering headers.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/api.py` | Changed | Adds customer cookie session support, session endpoint, cookie clearing on logout and async keep-alive streaming. |
| `frontend/app.js` | Changed | Restores the session and latest chat on load, uses signed-in checks compatible with cookie sessions, wires quick prompts. |
| `templates/index.html` | Changed | Hides the thread id, adds assistant identity, quick prompts and cleaner chat layout while keeping existing ids. |
| `frontend/styles.css` | Changed | Adds chat header, avatar, quick prompts, improved bubbles, composer and responsive styling. |
| `tests/test_phase2_chat_resilience_and_streaming.py` | New | Offline tests for CR1-CR10. |
| `specs/23-phase2-chat-resilience-and-streaming/*` | New | Spec, plan and task tracking. |

## 3. Data
- Cookie name: `customer_session`, value: existing opaque session token, `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` on HTTPS/Vercel, max age equal to the session TTL.
- `GET /api/session` response:
```json
{"customer_id": "C-101", "name": "Ayesha Khan"}
```
- Auth precedence: Authorization bearer header first; if present it must be valid. Otherwise use the cookie.
- SSE commentary keep-alive frame: `: keep-alive\n\n`, ignored by the existing parser.
- SSE event shapes remain unchanged: `delta`, `done`, `error`.
- No browser storage is introduced.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `_customer_token(request)` | request | bearer token when present, otherwise cookie token | CR2 |
| `require_customer(request)` | request | authenticated customer id or 401 | CR2 |
| `customer_login(request, response, payload)` | request, response, credentials | token payload and Set-Cookie | CR1 |
| `customer_logout(request, response, customer)` | request, response, customer id | revokes token and deletes cookie | CR4 |
| `customer_session(customer_id)` | authenticated customer | id and name | CR3 |
| `_stream_customer_chat(...)` | backend turn details | async SSE frames with keep-alive and paced deltas | CR8, CR9 |
| `isSignedIn()` | none | true when a token or restored customer id exists | CR5 |
| `restoreSession()` | none | restores identity and latest conversation from cookie session | CR5 |
| `fillPrompt(text)` | quick prompt text | fills the message input without sending | CR7 |

Frontend details:
- `authHeaders` adds Authorization only when `state.token` is non-empty; keep the split literal markers required by existing static tests.
- `restoreSession` calls `/api/session`, sets `state.customerId` and `state.customerName`, calls `newThread` and `restoreLatestConversation`, then shows chat; on failure it clears any partial state and stays on the entry screen.
- Call `void restoreSession()` during init after wiring events.
- Replace token-only guards with `isSignedIn()` so cookie-restored sessions work.
- Logout always calls `/api/logout` when signed in so the cookie is cleared even when `state.token` is empty after a restore.
- Quick prompt buttons carry `data-prompt`; clicking fills the input and focuses it, never auto-sends.
- Keep safe `textContent` rendering and abort/stale-stream checks.

Backend details:
- Add `CUSTOMER_SESSION_COOKIE = "customer_session"` and `STREAM_HEARTBEAT_SECONDS = 10.0`.
- Keep `STREAM_CHUNK_CHARS = 12` and `STREAM_CHUNK_DELAY_SECONDS = 0.03` so chunks are visible while normal replies remain under two seconds.
- `_stream_customer_chat` is an async generator: start `_execute_customer_chat` with `asyncio.to_thread` in a task, wait in `STREAM_HEARTBEAT_SECONDS` intervals yielding keep-alive comments, then emit paced safe deltas with `await asyncio.sleep`.
- Add `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no` and `Connection: keep-alive` to the streaming response.
- On logout delete the cookie with matching path/security attributes; revoke the token resolved from bearer or cookie.

## 5. Screens
The entry and login screens keep their structure with lighter polish. The customer chat shows a compact assistant header with a round QB avatar, name and signed-in customer, and a hidden UUID. A row of quick prompts sits under the header when the chat is empty; clicking one fills the composer. User and assistant messages use clearer bubbles with labels, sources and ticket details. The composer stays readable on mobile with a full-width send button.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_CR1_login_sets_secure_httponly_session_cookie` | CR1-a | `tests/test_phase2_chat_resilience_and_streaming.py` |
| `test_CR2_cookie_auth_and_bearer_precedence` | CR2-a | `tests/test_phase2_chat_resilience_and_streaming.py` |
| `test_CR3_session_endpoint_restores_identity` | CR3-a | `tests/test_phase2_chat_resilience_and_streaming.py` |
| `test_CR4_logout_revokes_cookie_and_bearer_sessions` | CR4-a | `tests/test_phase2_chat_resilience_and_streaming.py` |
| `test_CR5_frontend_restores_session_on_load_without_browser_storage` | CR5-a, CR5-b | `tests/test_phase2_chat_resilience_and_streaming.py` |
| `test_CR6_thread_id_is_hidden_from_customer_view` | CR6-a | `tests/test_phase2_chat_resilience_and_streaming.py` |
| `test_CR7_chat_ui_has_polish_and_quick_prompts` | CR7-a | `tests/test_phase2_chat_resilience_and_streaming.py` |
| `test_CR8_async_stream_sends_keep_alive_and_paced_fragments` | CR8-a, CR8-b | `tests/test_phase2_chat_resilience_and_streaming.py` |
| `test_CR9_safe_stream_contract_stays_intact` | CR9-a | `tests/test_phase2_chat_resilience_and_streaming.py` |
| Full existing suite | CR10-a | `tests/` |

## 7. Risks
- Existing static tests require the `thread-id` id, split auth literal markers and `state.token = ""`; keep them while hiding the UUID visually.
- Logout tests expect 401 after logout; cookie deletion must match path and the token must be revoked from the cookie as well as bearer.
- Existing tests expect unauthenticated requests to fail; a cookie set by a previous login in the same client can affect them, so cookie auth must remain strict and logout must clear it.
- Async streaming must still work with FastAPI's test client and keep existing event ordering; keep heartbeat comments out of parsed events.
- The serverless function duration limit stays at 60 seconds; keep-alive frames help keep the connection alive but do not change model speed.
- No new dependencies or raw model streaming.
