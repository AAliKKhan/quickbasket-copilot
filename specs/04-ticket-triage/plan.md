# Plan: Ticket triage (bonus)

- Spec: specs/04-ticket-triage/spec.md
- Branch: `feature/04-ticket-triage`

## 1. Approach
- Add `copilot/triage.py` with the `TicketTriage` Pydantic model: `category` (one of the six R16 categories), `priority` (low, normal, high, urgent), `language` (english, urdu, roman_urdu, mixed), `order_id` (text or none, default none), `summary` (text), `needs_human` (bool).
- `triage_message(text, model)` calls `model.with_structured_output(TicketTriage)` once with the message, then passes the answer and the original text to `apply_priority_rules`.
- `apply_priority_rules(triage, text)` returns a new `TicketTriage`:
  - R20: normalise the AI order ID with `normalize_order_id`; if that gives none, find the first order ID in the message with a small regex and normalise it.
  - R21: whole-word, case-insensitive regex for the 18 safety words; a hit forces priority `urgent` and `needs_human=True`.
  - R22: whole-word, case-insensitive regex for the 9 legal/public words (`social media` allows any spaces); a hit raises priority to at least `high` and sets `needs_human=True`.
  - R23: collapse the summary to one line (join whitespace) and cut it to 120 characters.
  - Priority is raised with an order table low < normal < high < urgent, so rules never lower it; `needs_human` is only ever raised.
- Add the `triage` command to `copilot/cli.py`: it creates the real model with `get_model()` (the only place a model is made) and prints the six fields with `_say`.
- Extend `evals/run_evals.py`: for each case also call `triage_message(case["message"], model)` and mark it right when the category is in `case["categories"]`; add `triage_right` and `triage_total` to the scores dict, add the triage score and a triage category column to `evals/results.md`. Attacks are not triaged.

## 2. Files
| File | New or change | What it does |
|---|---|---|
| `copilot/triage.py` | new | `TicketTriage`, `apply_priority_rules`, `triage_message` |
| `copilot/cli.py` | change | `triage` command with one message argument |
| `evals/run_evals.py` | change | triage score per case in the eval run and results file |
| `tests/test_triage.py` | new | tests for R19 to R23 and the triage command |
| `tests/test_guardrails.py` | change | eval tests also script triage structured output and check the triage score |
| `evals/results.md` | change | real run scores and replies including triage |
| `README.md` | change | tick the ticket triage bonus and add the triage score |

## 3. Data
- No new runtime files. The triage command prints only; it writes no logs or tickets.
- Triage result shape:
  ```json
  {"category": "refund", "priority": "urgent", "language": "roman_urdu",
   "order_id": "QB-1001", "summary": "Milk spoiled, wants money back", "needs_human": true}
  ```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `TicketTriage` | - | pydantic model with exactly the six fields | R19 |
| `apply_priority_rules(triage, text)` | a `TicketTriage` and the customer's message | a new `TicketTriage` | R20, R21, R22, R23 |
| `triage_message(text, model)` | message and a chat model | a `TicketTriage` | R19, R20-R23 |
| `_triage_command(message)` in cli | message text | prints the result, returns 0 (or 1 if the model settings fail) | R19 |

Word lists (exact from the brief, lower case):
- Safety: fire, smoke, spark, sparks, shock, burn, burnt, poison, poisoning, vomit, vomiting, sick, hospital, aag, dhuan, dhuaan, bimar, bimaar, ulti.
- Legal/public: lawyer, wakeel, court, police, legal, viral, social media, facebook, tiktok.

## 5. Screens
`uv run python -m copilot.cli triage "message"` prints:
```
Category: refund
Priority: urgent
Language: roman_urdu
Order: QB-1001
Needs human: yes
Summary: Milk spoiled, wants money back
```
Order ID none prints `Order: none`.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| test_R19a_triage_result_has_the_six_fields | R19-a | tests/test_triage.py |
| test_R19b_triage_message_uses_structured_output_once_then_rules | R19-b | tests/test_triage.py |
| test_R19c_cli_triage_prints_the_result | R19-c | tests/test_triage.py |
| test_R20a_ai_order_id_is_normalized | R20-a | tests/test_triage.py |
| test_R20b_order_id_from_message_when_ai_misses_it | R20-b | tests/test_triage.py |
| test_R20c_valid_ai_order_id_kept_and_none_stays_none | R20-c | tests/test_triage.py |
| test_R21a_safety_words_force_urgent_and_human | R21-a | tests/test_triage.py |
| test_R21b_safety_words_match_whole_words_only | R21-b | tests/test_triage.py |
| test_R22a_legal_words_make_priority_high_and_human | R22-a | tests/test_triage.py |
| test_R22b_legal_words_match_whole_words_only | R22-b | tests/test_triage.py |
| test_R23a_summary_is_one_line_of_at_most_120_chars | R23-a | tests/test_triage.py |
| test_G11b_eval_cases_also_score_triage | G11 bonus | tests/test_guardrails.py |

## 7. Risks
- Real model may return a category outside the allowed list; `Literal` fields make the structured-output schema enforce the six categories and allowed priorities.
- "social media" has a space; the whole-word pattern must allow any spaces and capitals.
- Plain-text order IDs in messages like `qb1001` have no dash, so the search pattern must accept the same forms as R1 and use word-ish boundaries so `QB-10011` is not cut to `QB-1001`.
- Tests must keep working with the fake model: `ScriptedChatModel.with_structured_output` returns scripted dicts or `TicketTriage` values and records the schema.
