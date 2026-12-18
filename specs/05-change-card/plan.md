# Plan: Client change card (bonus)

- Spec: specs/05-change-card/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
- Record the approved practice change card only in the spec, `copilot/store.py` and the system prompt in `copilot/agent.py`; never edit `data/policies.md` or any other file in `data/`.
- In `copilot/store.py`, add `electronics` to the categories accepted for reason `changed_mind`, and add one small helper that returns the refund day limit for a category and reason: 3 days for electronics + `changed_mind`, otherwise the existing category limit from `_REFUND_DAYS`.
- `check_refund` uses that helper for its day-limit check and refusal message; `issue_refund` already calls `check_refund` again before paying, so it enforces the card with no extra logic.
- In `copilot/agent.py`, add a `CHANGE_CARD_RULES` constant stating that the card updates the refund policy for electronics + `changed_mind` to 3 days and all other rules stay the same; append it to the system prompt after the given policies so it is clear the update wins over the old written line.
- Change the one old store test that now disagrees (it expects electronics `changed_mind` to be refused) and say why here; add tests first for the new 3-day boundary, issuing refunds, and the prompt update.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/store.py` | change | add electronics to `changed_mind`, add `_refund_days` override for electronics + `changed_mind` (3 days), use it in `check_refund` |
| `copilot/agent.py` | change | add `CHANGE_CARD_RULES` and append it after the store policies in `_build_system_prompt` |
| `tests/test_store.py` | change | update R10h for the approved card; add R11d boundary and R14d issue-refund recheck tests |
| `tests/test_agent.py` | change | add R25b test that the system prompt contains the change card update after the policies |
| `README.md` | change | tick `Bonus: client change card` |
| `specs/05-change-card/spec.md` | change | set Status to Done when all tests pass |

Ignored note for readers: `specs/05-change-card/spec.md` is in this repository for documentation; no runtime file stores the card.

## 3. Data
- No new runtime files and no change to `data/`.
- Refund check result stays the same shape; example for day 3 of a delivered electronics item:
  ```json
  {"eligible": true, "amount": 2400, "message": "Refund of 2400 is allowed for E-404 in order QB-1008 (changed_mind)."}
  ```
- Refusal on day 4 says: `The refund window for electronics items is 3 days; ...`

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `_refund_days(category, reason_key)` | category name and normalised reason name | 3 for `electronics` + `changed_mind`; otherwise `_REFUND_DAYS.get(category, 7)` | Change card, R11 |
| `Store.check_refund(order_id, sku, reason)` | order ID, SKU and reason (existing) | eligibility, amount and message using `_refund_days` | Change card, R10, R11, R14 |
| `Store.issue_refund(order_id, sku, reason)` | order ID, SKU and reason (existing) | unchanged; still calls `check_refund` first | Card-c, R14 |
| `_build_system_prompt(data_dir)` | data directory path (existing) | behaviour rules + given policies + `CHANGE_CARD_RULES` | Card-d, R25 |

Constants:
- `_CHANGED_MIND_ELECTRONICS_DAYS = 3`
- `_REASON_CATEGORIES["changed_mind"] = frozenset({"grocery", "household", "electronics"})`
- `CHANGE_CARD_RULES = "Change card update (supersedes the refund policy above for this case only): changed_mind is accepted for electronics within 3 days of delivery. All other refund rules are unchanged."`

## 5. Screens
No new screen. Staff see the new behaviour through the existing `check_refund` / `issue_refund` tools and chat replies; CLI and future backend use the same agent and store.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_R10h_changed_mind_fresh_refused_electronics_allowed` (changed from `test_R10h_changed_mind_fresh_electronics_refused` because the approved card now allows electronics `changed_mind`) | Card-a | `tests/test_store.py` |
| `test_R11d_changed_mind_electronics_day_3_fine_day_4_too_late` | Card-b | `tests/test_store.py` |
| `test_R14d_changed_mind_electronics_issue_refund_rechecks_card_rule` | Card-c | `tests/test_store.py` |
| `test_R25b_instructions_carry_the_change_card_update` | Card-d | `tests/test_agent.py` |

Existing tests for fresh changed-mind refusal, grocery/household changed-mind, electronics other reasons, 1-day/7-day windows and R25a prompt lines must stay passing unchanged.

## 7. Risks
- Day counting could use the wrong boundary; test day 3 and day 4 with a delivery date whose offset is exact (`QB-1003` delivered 2026-12-14 → allowed 2026-12-17, refused 2026-12-18).
- The model could keep following the old policy line in `data/policies.md`; keep the given policies untouched but place `CHANGE_CARD_RULES` after them in the system prompt, and verify it is present with R25b.
- Widening the rule too far; existing R10/R11 tests for fresh, grocery, household and electronics other reasons protect the unchanged windows.
- Tests must not rely on real model or `.env`; `make_agent` already uses `ScriptedChatModel`, and store tests construct `Store` directly.
