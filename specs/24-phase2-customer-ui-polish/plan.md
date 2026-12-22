# Plan: Customer interface polish (Phase 2)

- Spec: specs/24-phase2-customer-ui-polish/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Keep the existing HTML structure, IDs and JavaScript behavior, and layer visual polish through a few small semantic wrappers and a larger stylesheet refresh. Add decorative icons and badges in the markup, then use CSS variables, gradients, shadows, spacing, focus states and responsive rules to make the whole customer flow feel cohesive. No behavior, wording or API changes beyond adding non-interactive presentation elements and a composer hint.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `templates/index.html` | Changed | Adds decorative entry icons, a login badge, a support status pill and a composer keyboard hint. |
| `frontend/styles.css` | Changed | Refreshes layout, cards, badges, bubbles, composer, tickets panel, motion and mobile styling. |
| `tests/test_phase2_ui_polish.py` | New | Offline static tests for UI1-UI8. |
| `specs/24-phase2-customer-ui-polish/*` | New | Spec, plan and task tracking. |

## 3. Data
- No new API data, storage or behavior.
- New presentation-only markup:
  - Entry icons: decorative text badge inside each entry card, `aria-hidden="true"`.
  - Login badge: decorative brand mark above or beside the login heading, `aria-hidden="true"`.
  - Chat support pill: decorative dot plus short label inside the header.
  - Composer hint: plain helper text associated visually with the composer, not a live region.
- All existing IDs and required markers remain.

## 4. Functions
No JavaScript functions are added or changed. Existing `fillPrompt`, `restoreSession`, streaming and auth functions stay untouched.

## 5. Screens
- Entry: stronger hero spacing and two richer cards with icon badges, numbered or labeled eyebrows, hover lift and clear action buttons.
- Login: centered card with subtle green top accent, brand badge, clearer labels, focused input rings and an inviting primary action.
- Chat: refined dark green header with avatar and status pill, softer quick-prompt chips, spacious message bubbles with subtle depth and entrance motion, bubble-style typing indicator, elevated composer with keyboard hint and card-style tickets panel.
- Mobile: compact topbar, stacked header controls, wrapped prompts, comfortable message width and full-width send button.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_UI1_entry_screen_has_polished_cards_and_icons` | UI1-a | `tests/test_phase2_ui_polish.py` |
| `test_UI2_login_screen_has_badge_and_clear_actions` | UI2-a | `tests/test_phase2_ui_polish.py` |
| `test_UI3_chat_header_has_identity_status_and_hidden_id` | UI3-a | `tests/test_phase2_ui_polish.py` |
| `test_UI4_chat_area_has_bubbles_composer_hint_and_tickets_styling` | UI4-a | `tests/test_phase2_ui_polish.py` |
| `test_UI5_mobile_rules_cover_chat_and_composer` | UI5-a | `tests/test_phase2_ui_polish.py` |
| `test_UI6_motion_is_subtle_and_disabled_for_reduced_motion` | UI6-a | `tests/test_phase2_ui_polish.py` |
| `test_UI7_existing_markers_and_safe_frontend_remain` | UI7-a | `tests/test_phase2_ui_polish.py` |
| Full existing suite | UI8-a | `tests/` |

## 7. Risks
- Overwriting `display` on elements with the `hidden` attribute could break hide/show behavior; keep the global `[hidden]` rule and avoid overriding it on hidden controls.
- Shared CSS also affects the staff page; keep shared button and panel changes compatible.
- New animations must be disabled under reduced motion and must not delay interaction.
- Keep all static test markers such as `id="thread-id"`, quick prompts and forbidden-API constraints intact.
- Avoid external fonts, images or URLs because earlier tests forbid external URLs in assets.
