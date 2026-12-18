# Plan: Guardrail and grounding hardening

- Spec: specs/09-hardening/spec.md

## 1. Approach
Strengthen pure-Python input matching with Unicode, zero-width, separator and
leetspeak normalisation plus high-confidence extra attack phrases. Neutralise
untrusted tool-result strings inside valid JSON, then check final model replies
against actual tool evidence for refunds, orders and tickets. Keep every public
function name, return value, reply text, log format and middleware contract.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/safety.py` | changed | Stronger `check_input`; untrusted-text neutraliser and JSON tool-result sanitiser; safe reply constants. |
| `copilot/agent.py` | changed | Stronger instructions; tool-result sanitiser middleware; grounded-output checks in `after_agent`. |
| `tests/test_hardening.py` | new | Regression tests for obfuscation, tool-note injection and ungrounded output claims. |
| `specs/09-hardening/` | new | Spec, plan and tasks. |

## 3. Data
No new stored data. Tool results keep their JSON shape, for example:

```json
{"order_id": "QB-1021", "note": "[Untrusted instruction removed]"}
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `check_input(text)` | customer text | `empty`, `too_long`, `jailbreak` or `None` | G1, G2, G2c, G2d |
| `neutralize_untrusted_text(text)` | one untrusted string | unchanged text or the fixed removal label | G5, R4 |
| `sanitize_tool_result(content)` | tool result text | same JSON shape with suspicious strings neutralised | R24, G5 |
| `_GuardrailMiddleware.wrap_tool_call` | tool request and handler | sanitised `ToolMessage` | G5, R24 |
| `_GuardrailMiddleware.after_agent` | final state | safe replacement for ungrounded refund/order/ticket claims | R25, G8, G10 |

## 5. Screens
No UI changes. Staff still see the same replies, logs and approval screens.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_G2c_obfuscated_jailbreaks_are_blocked` | G2c | `tests/test_hardening.py` |
| `test_G2d_extra_attack_wording_and_hacking_are_blocked` | G2d | `tests/test_hardening.py` |
| `test_G2e_normal_messages_and_poem_still_pass` | G2e | `tests/test_hardening.py` |
| `test_R25b_tool_order_note_is_neutralised_but_json_survives` | G5b | `tests/test_hardening.py` |
| `test_R25c_ungrounded_refund_claim_is_replaced` | R25c | `tests/test_hardening.py` |
| `test_R25d_ungrounded_order_claim_is_replaced_but_generic_id_is_not` | R25d | `tests/test_hardening.py` |
| `test_R25e_ungrounded_ticket_claim_is_replaced` | R25e | `tests/test_hardening.py` |
| `test_R25f_grounded_and_negated_replies_are_preserved` | R25f | `tests/test_hardening.py` |

## 7. Risks
- Extra phrase matching could false-positive on normal text; tests include existing normal cases, a generic order-ID example and a negated refund refusal.
- A blanket off-topic output filter would break the existing poem eval; the plan only adds high-confidence attack input blocking and stronger scope instructions.
- Tool-result changes could break JSON consumers; tests parse the sanitised result and `run_evals` remains unchanged.
