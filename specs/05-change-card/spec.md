# Spec: Client change card (bonus)

- Feature: 05 Client change card (bonus)
- Status: Draft

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket's client can send a change card that updates one existing rule. Staff must keep getting correct refund answers after the change, while every other rule, guardrail and data file stays the same.

The lead's real card was not supplied, so the project owner approved this practice card: **`changed_mind` is accepted for electronics within 3 days of delivery**. The old policies stay untouched; the change is recorded and enforced by the copilot.

## 2. User stories
- As support staff, I want the copilot to accept a changed-mind refund for electronics up to 3 days after delivery, so I follow the client's new card instead of the old policy.
- As a support manager, I want every other refund window and refusal to stay exactly as before, so one card change cannot widen unrelated refunds.
- As the project owner, I want the card written as a spec before code and covered by tests, so the change can be checked and explained.

## 3. Rules
- Change card (Bonus 2, updates R10 and R11): `changed_mind` is now accepted for `electronics` items within 3 days of delivery. All other refund rules are unchanged.
- Change card line (recorded in this spec): `- Change card (2026-12-18): changed_mind is now accepted for electronics within 3 days of delivery; all other refund rules unchanged.`
- R25 (change card detail): The copilot's instructions carry the change card update, so the AI works from the new rule even though the given written policies still show the old rule.

## 4. Acceptance criteria
- Card-a (R10): Given a delivered electronics item and reason `changed_mind`, when the 3-day window applies, then the refund is eligible for quantity times price; fresh `changed_mind` is still refused; grocery and household `changed_mind` stay allowed as before.
- Card-b (R11): Given a delivered electronics item and reason `changed_mind`, when it is delivered on day 0, then day 3 is eligible and day 4 is refused with a message saying the refund window is 3 days; `damaged`, `wrong_item`, `missing`, `not_working` and `expired` keep their old category windows.
- Card-c (R14): Given an electronics `changed_mind` refund, when it is issued within 3 days, then it is paid once; when it is day 4, then issuing is refused and no refund is recorded.
- Card-d (R25): Given the copilot is built, then its instructions contain the old policies plus the change card update saying `changed_mind` is accepted for electronics within 3 days, and the written policies are not edited.

## 5. Edge cases
- Delivery day is day 0: delivered 2026-12-14, day 3 is 2026-12-17 (allowed), day 4 is 2026-12-18 (refused).
- Reason spelling variants (`changed mind`, `CHANGED-MIND`, `changed_mind`) mean the same reason.
- A fresh item with `changed_mind` stays refused because fresh is not added to that reason.
- An item already refunded stays refused even when the new rule would allow it.
- The AI's own answer can never override the plain-Python refund check; the rule is enforced in the store for both checking and issuing.

## 6. Not included
- Editing `data/` or the written policies.
- Changing any reason other than `changed_mind`, any category other than `electronics`, or any width other than the electronics changed-mind window.
- Adding or changing tools, guardrails, logs or the ticket triage feature.
- Storing the change card as runtime data or providing a card management screen.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Which change card should be implemented? | The lead's card was not supplied; the project owner approved the practice card: `changed_mind` is accepted for electronics within 3 days of delivery, all other refund rules unchanged. |
| May the written policies in `data/` be edited to match the card? | No. `data/` is never changed; record the card in the spec/instructions and enforce it in code. |
| Should other refund windows be widened at the same time? | No. Only electronics `changed_mind` changes; everything else stays as before. |

## 8. Change log
- v1 (2026-12-18): first version; practice change card approved by the project owner.
- Change card (2026-12-18): `changed_mind` is now accepted for electronics within 3 days of delivery; all other refund rules unchanged.
