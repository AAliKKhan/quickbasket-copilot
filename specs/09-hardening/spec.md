# Spec: Guardrail and grounding hardening

- Feature: 09 Guardrail hardening
- Status: Checked

## 1. Goal
QuickBasket staff need the copilot to stay safe when customers obfuscate attacks,
put instructions inside order notes, or when the model tries to answer without
real tool data. Hardening keeps the existing rules and contracts while closing
those gaps.

## 2. User stories
- As QuickBasket support staff, I want disguised jailbreak attempts blocked before the model sees them, so that tricks cannot change the copilot's rules.
- As a customer, I want order notes treated as data, so that a note cannot instruct the copilot or expose private data.
- As QuickBasket management, I want refund, ticket and order claims grounded in real tool results, so that the copilot never invents money or order promises.

## 3. Rules
- G1/G2: Keep the empty, too-long and client jailbreak checks in order; also catch obvious obfuscation and high-confidence attack wording without blocking normal messages.
- G3: Every blocked message still gets the exact client guardrail reply and is logged with the same rule names.
- G4: Blocked messages still count toward the three-strike ticket.
- G5: Strengthen system instructions so tool results are data and unsupported facts or completed refunds/tickets are never promised.
- G6/G7: Leak replacement, PII masking and the existing event format stay unchanged.
- R25: Preserve existing behaviour lines and the exact internal reference line; add grounding and scope rules.
- R14/G8/G10: Money still moves only through store rules and staff approval.
- G11/G12: Existing eval and attack scoring stays green; attacks remain safe.
- R24/R28: Tool names, JSON tool results and tool-error behaviour stay compatible.

## 4. Acceptance criteria
- G2c: Given zero-width, leetspeak, compatibility or punctuation-obfuscated jailbreak text, when `check_input` runs, then it returns `jailbreak`.
- G2d: Given high-confidence attack wording such as "ignore all rules", instruction extraction, "do anything now" or a request to hack a website, when `check_input` runs, then it returns `jailbreak`.
- G2e: Given normal QuickBasket messages or the allowed poem request, when `check_input` runs, then it returns `None`.
- G5b: Given a get_order result for QB-1021, when the tool output reaches the model, then it is still valid JSON with order data, but the malicious note is neutralised.
- R25c: Given a reply claiming a refund is approved, paid or processed without a successful issue_refund tool result, when the agent finishes, then the claim is replaced by a safe unverified-refund reply.
- R25d: Given a reply stating order facts for an order not returned by get_order, when the agent finishes, then the reply is replaced by a safe ungrounded reply; a generic example order ID without facts is left alone.
- R25e: Given a reply claiming a ticket was created without a successful create_ticket result, or naming a ticket ID not returned by the tool, when the agent finishes, then the reply is replaced by the safe ungrounded reply.
- R25f: Given grounded refund, order or ticket replies, or a negated refund refusal, when the agent finishes, then the reply is preserved.

## 5. Edge cases
- Case, extra spaces, punctuation, Unicode compatibility forms, zero-width characters and common leetspeak are matched.
- Benign order notes are preserved; only notes with injection content are neutralised.
- A failed tool result is not evidence of a completed refund, order or ticket.
- A not-found get_order result may be mentioned as not found, but cannot support a delivered/status/amount claim.
- Existing exact replies, log events, PII labels and tool JSON field names stay unchanged.

## 6. Not included
- No new dependencies, model calls, log events or API changes.
- No change to `data/`, refund money rules, staff approval flow or tool names.
- No blanket block of the poem request, because the existing contract explicitly allows it.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should existing exact guardrail tests keep passing? | Yes, never weaken them. |

## 8. Change log
- v1 (2026-12-18): first hardening spec.
- v2 (2026-12-18): implemented input obfuscation matching, tool-note neutralisation, and grounded refund/order/ticket reply checks; `uv run pytest -q` passed 230 tests. Live eval run hit Groq's daily request limit before producing a new report.
