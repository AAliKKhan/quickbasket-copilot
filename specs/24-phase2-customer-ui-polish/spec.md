# Spec: Customer interface polish (Phase 2)

- Feature: 24 Phase 2: Customer interface polish
- Status: Done

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
The customer flow works, but the screens still look plain and slightly generic. Give the entry, login and chat screens a cohesive, modern QuickBasket look with clearer hierarchy, friendlier cards, refined chat bubbles, a polished composer and better mobile behavior, while keeping every existing control, ID and behavior unchanged.

## 2. User stories
- As a customer, I want the first screen to feel inviting and easy to scan, so that I can quickly choose customer chat or staff login.
- As a customer, I want the login screen to feel trustworthy and focused, so that I can enter my details confidently.
- As a customer, I want the chat screen to feel like a modern messaging app, so that reading replies and sending messages is comfortable.
- As a customer on a phone, I want the layout to fit comfortably without cramped controls or horizontal scrolling.
- As a customer who prefers reduced motion, I want decorative animation disabled so that the interface stays calm.
- As a support lead, I want this to remain visual polish only, so that no behavior, API, auth or content rules change.

## 3. Rules
- UI1: The entry screen must present the customer and staff choices as polished cards with a small decorative icon, clearer visual hierarchy, hover/focus feedback and consistent spacing.
- UI2: The login screen must look like a focused sign-in card with a small brand badge, stronger heading hierarchy, improved input focus states and a clear primary action.
- UI3: The chat header must show a compact assistant identity, a small support status pill, a readable signed-in line and tidy action buttons without showing the hidden chat identifier.
- UI4: The chat area must use refined assistant and user bubbles, a clear welcome message presentation, a styled loading status, a polished composer with a short keyboard hint and a cleaner tickets panel.
- UI5: The layout must adapt cleanly to small screens, including stacked header actions, wrapping quick prompts, a full-width send button and comfortable message width.
- UI6: Add subtle entrance and hover motion, and disable all non-essential motion under reduced-motion preferences.
- UI7: Keep all existing element IDs, required static markers, quick-prompt behavior, accessibility labels, safe text rendering, auth and streaming behavior unchanged.
- UI8: All earlier Phase 1 and Phase 2 behavior and tests must keep passing unchanged.

## 4. Acceptance criteria
- UI1-a: Given the entry screen is rendered, then both entry cards include a decorative icon, a description and a prominent action, with visible hover/focus styling.
- UI2-a: Given the login screen is rendered, then it includes a brand badge, refined fields and a full-width primary login button.
- UI3-a: Given the chat is open, then the header shows the assistant avatar, name, support status pill, signed-in customer and the existing action buttons, with the thread id still hidden.
- UI4-a: Given a conversation is shown, then messages have distinct assistant/user bubble styling, the loading status is a styled bubble, the composer includes a keyboard hint and the tickets panel has a card treatment.
- UI5-a: Given a small viewport, then header actions wrap, quick prompts stack or wrap, the send button becomes full width and messages remain within the viewport.
- UI6-a: Given reduced motion is enabled, then message, hover and typing animations are disabled.
- UI7-a: Given the full offline suite, then every existing test still passes.

## 5. Edge cases
- Long customer names or action labels must wrap without pushing controls off screen.
- Long messages and ticket summaries must still wrap safely.
- The hidden thread identifier must remain in the markup for earlier tests but stay invisible and hidden from assistive technology.
- The composer hint must not be announced as an error or status message.
- Existing static tests must not see forbidden browser storage, HTML injection or external URLs.

## 6. Not included
- Changing wording of business replies, prompts, quick-prompt actions, auth, streaming, APIs or data.
- New dependencies, web fonts, external images or JavaScript frameworks.
- Redesigning staff functionality beyond shared visual consistency.
- New business rules or behavior.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| What should be polished? | More visual polish across the customer flow. |
| Should behavior change? | No; keep all existing controls, IDs and logic working. |

## 8. Change log
- v1 (2026-12-22): first version for the extra customer UI polish request.
- v2 (2026-12-22): implementation done; full suite passes.
