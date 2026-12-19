# Plan: Landing entry for customers and staff

- Spec: specs/11-landing-entry/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Keep the existing single-page chat at `/` and add a landing section above it in the same document. The chat panel starts with the `hidden` attribute, so all existing chat markers remain in the served HTML for compatibility and tests, while the landing screen is the only visible content. A small amount of plain vanilla JavaScript toggles the two views, focuses the right control, and reuses the existing chat thread state. Staff entry is a normal same-origin link to `/staff`, letting the existing server-side redirect and session check handle login and panel access. Add styles for the landing cards/actions, a back control, and narrow-screen stacking.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `templates/index.html` | Changed | Adds the landing section with customer and staff choices, marks the chat panel hidden initially, and adds a back-to-entry control inside the chat toolbar. Keeps existing chat IDs and static assets. |
| `frontend/app.js` | Changed | Adds landing/chat view toggling, customer entry handler, back-to-entry handler, and focus management while preserving existing chat logic. |
| `frontend/styles.css` | Changed | Styles the landing panel, action buttons, chat toolbar action group, and responsive stacked layout. |
| `tests/test_frontend.py` | Changed | Adds static and served-page acceptance tests for the landing entry, view toggling hooks, staff separation, accessibility and responsive styles. |

## 3. Data
No new persisted data. Existing in-page chat state is reused:
```text
state = { threadId: "<uuid>", sending: false }
visible view = "landing" | "chat"
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `showLanding` | none | none; hides chat, shows landing, focuses customer entry | ENTRY1, ENTRY1-a |
| `showChat` | none | none; hides landing, shows chat, focuses message input | ENTRY1-a |
| Existing `newThread`, `sendChat`, `handleChatResponse` | unchanged | unchanged | ENTRY1-c, ENTRY1-f |

## 5. Screens
- Landing view: home page title and short guidance, one customer card/button ("Customer chat") and one staff link styled as a button ("Staff login"). Customer click reveals the chat on the same page. Staff click navigates to `/staff` and therefore to `/staff/login` when signed out.
- Chat view: existing thread bar, messages and composer, plus a "Back" control that returns to the landing view. Existing "New chat" and chat behavior remain unchanged.
- Narrow screens: landing actions stack vertically and span the available width; focus outlines stay visible.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_ENTRY1a_home_has_landing_with_two_entry_choices_and_hides_chat` | ENTRY1, ENTRY1-d | `tests/test_frontend.py` |
| `test_ENTRY1b_customer_entry_reveals_chat_and_back_returns_to_landing` | ENTRY1-a, ENTRY1-b | `tests/test_frontend.py` |
| `test_ENTRY1c_staff_entry_links_to_staff_route_which_redirects_to_login` | ENTRY1-b, ENTRY1-c | `tests/test_frontend.py` |
| `test_ENTRY1d_landing_assets_accessible_responsive_and_safe` | ENTRY1-d, ENTRY1-e | `tests/test_frontend.py` |
| Existing frontend, staff-auth and API tests | ENTRY1-c, ENTRY1-f | `tests/` |

## 7. Risks
- Existing frontend tests assert chat markers are present in `/` HTML; keeping the chat panel in the document with `hidden` preserves those markers while satisfying the landing-first requirement.
- Existing tests forbid staff-panel markers and scripts on `/`; the staff choice is only a same-origin link to `/staff`, so no staff data or script is added to the public page.
- JavaScript errors could leave the chat unreachable; keep the toggle code small, guard missing elements, and test static handlers plus browser syntax.
