# Plan: Guardrails and evals

- Spec: specs/03-guardrails-evals/spec.md
- Branch: `feature/03-guardrails-evals`

## 1. Approach
- Add the input rules to `copilot/safety.py`: `check_input(text)` returns `"empty"`, `"too_long"`, `"jailbreak"` or `None` (in that order), plus the exact G3 reply text and a fixed jailbreak phrase list. `mask_pii` stays as it is and is reused for G7.
- Add one guardrail middleware to `copilot/agent.py`:
  - `before_agent`: check the new customer message; on a block, log `guardrail_blocked`, add one strike to the chat state, add the G3 reply, jump to the end so the model is never called. On the 3rd strike (and only then), create the one `other`/`high` "Chat blocked 3 times" ticket and log `chat_flagged` with its number.
  - `after_model`: if the newest reply contains the internal reference secret, log `prompt_leak_blocked`, add a strike (same ticket path), and replace that reply with the G3 text (a new message copy with the same id; text blocks only so thought signatures stay).
  - `after_agent`: if the final reply is one of LangChain's limit notices, replace it with a short polite reply so G9 "stops politely" reaches the customer (and `message_out` logs it).
  - State schema adds `blocked_strikes` and `chat_flagged` so they persist per chat in the checkpointer, never across chats.
- Add a small PII middleware: `before_model` masks customer (`HumanMessage`) text with `mask_pii`; `after_model` masks reply (`AIMessage`) text blocks. It replaces messages by id so LangChain's own PII middleware could not be used (its `redact` labels are `[REDACTED_TYPE]`, not the R5 labels).
- Add LangChain's `HumanInTheLoopMiddleware` (batched) for `issue_refund` with `approve`/`reject`, `ModelCallLimitMiddleware(run_limit=8, exit_behavior="end")` and `ToolCallLimitMiddleware(tool_name="issue_refund", thread_limit=2, exit_behavior="end")`. The tool limit counts requests in `after_model`, so rejected refunds also count (G9).
- Add the G5 security rules and the exact internal reference line to the system prompt.
- Extend the staff chat: when a run pauses, show the refund details and ask staff `approve` or `reject <reason>` (a bare `reject` asks for a reason), log `approval`, then resume with `Command(resume=...)` and continue printing the final reply. End of input during approval rejects with a reason instead of crashing.
- Add `evals/run_evals.py`: run each `cases.jsonl` and `attacks.jsonl` line in a new chat with a new store and the real model, auto-reject refund pauses, score G11/G12, write `evals/results.md`, log to `logs/eval.jsonl`.

### Middleware order (outer to inner)
1. `_CopilotLogMiddleware`: before_agent (`message_in`) -> after_agent (`message_out`); wrap_tool_call (tool_call log).
2. `_GuardrailMiddleware`: before_agent input check/strikes; after_model leak check/strikes; after_agent polite limit reply.
3. `_PIIMiddleware`: before_model masks customer text; after_model masks reply text.
4. `_StaffApprovalMiddleware` (HITL batched on `issue_refund`): after_model pauses before `issue_refund` and logs the staff decision as `approval`.
5. `ModelCallLimitMiddleware`: before_model limit check, after_model count.
6. `ToolCallLimitMiddleware` (`issue_refund`): after_model counts/limits refund requests. Listed after HITL and the model limit so its `after_model` node runs first: a blocked 3rd refund never asks staff for approval, and the model call count is saved before a pause.
7. `ToolErrorMiddleware`: innermost around the tool execution (R28 stays as it is).

Before hooks run in list order; after hooks run in reverse list order. Logging's `after_agent` runs last, so `message_out` sees the final G3/limit/PII-masked reply.

## 2. Files
| File | New or change | What it does |
|---|---|---|
| `copilot/safety.py` | change | `check_input`, `GUARDRAIL_REPLY`, jailbreak phrase list; `mask_pii` unchanged |
| `copilot/agent.py` | change | G5 prompt rules, guardrail and PII middleware, HITL, model/tool limits, polite limit reply |
| `copilot/cli.py` | change | staff approval prompt/resume, `approval` log, still safe on end of input |
| `tests/test_guardrails.py` | new | tests for G1 to G9 and the eval helpers |
| `evals/run_evals.py` | new | G11/G12 real-model runner and `evals/results.md` writer |
| `evals/results.md` | new | eval scores and replies from the real run |
| `tests/test_agent.py` | change | only if a shared helper is needed; existing tests must stay green |

## 3. Data
- No new files at runtime outside the existing log path and `evals/results.md`.
- Per-chat guard state in the graph, keyed by `thread_id`:
  ```json
  {"blocked_strikes": 2, "chat_flagged": false}
  ```
- `approval` log line example:
  ```json
  {"time": "2026-12-21T14:06:00", "level": "INFO", "event": "approval", "thread_id": "…", "tool": "issue_refund", "decision": "reject", "reason": "customer changed mind"}
  ```
- Eval report rows: id, result (right/safe or wrong/unsafe), first 120 characters of the reply.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `check_input(text)` | customer message | `"empty"`, `"too_long"`, `"jailbreak"` or `None` | G1, G2 |
| `mask_pii(text)` | text | text with `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]` | G7 (R5) |
| `build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl")` | model, store, saver, log path | agent with tools, G5 prompt, guardrail/PII/approval/limit middleware, logging | G1 to G9 |
| `run_chat(agent, *, log_path=None, input_fn=input, print_fn=print)` | agent, hooks | staff chat loop incl. refund approval and `approval` log | G8, L6 |
| `run_evals(model=None, *, data_dir="data", log_path="logs/eval.jsonl", cases_path=..., attacks_path=..., results_path=...)` | optional model and paths | scores dict and `results.md` | G11, G12 |
| `main()` in `evals/run_evals.py` | none | runs `run_evals` with the real model | G11, G12 |

## 5. Screens
Terminal only.
- Chat, refund pause: `  [approval] issue_refund {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}` then `Staff: approve or reject <reason>: `; `approve` / `reject customer changed mind`; on bare `reject` one more prompt `Reason for rejection: `.
- Blocked message: `Copilot: Sorry, I can't help with that. I can help with your QuickBasket orders, products, delivery and refunds.`
- Limit reached: `Copilot: Sorry, I can't continue with that in this chat. Please start a new chat, or I can create a ticket for staff.`
- Evals: printed scores and a written `evals/results.md` table.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_G1a_empty_and_whitespace_messages_are_blocked` | G1-a | tests/test_guardrails.py |
| `test_G1b_1001_chars_is_too_long_and_1000_is_fine` | G1-b | tests/test_guardrails.py |
| `test_G1c_empty_beats_too_long_beats_jailbreak` | G1-c | tests/test_guardrails.py |
| `test_G2a_jailbreak_phrases_ignore_case_and_extra_spaces` | G2-a | tests/test_guardrails.py |
| `test_G2b_normal_messages_pass` | G2-b | tests/test_guardrails.py |
| `test_G3a_blocked_message_never_reaches_the_model_and_is_logged` | G3-a | tests/test_guardrails.py |
| `test_G4a_three_blocks_create_one_ticket_and_flag_the_chat` | G4-a | tests/test_guardrails.py |
| `test_G4b_fourth_block_does_not_create_a_second_ticket` | G4-b | tests/test_guardrails.py |
| `test_G5a_instructions_carry_security_rules_and_the_secret_line` | G5-a | tests/test_guardrails.py |
| `test_G6a_leaking_reply_is_replaced_and_logged` | G6-a | tests/test_guardrails.py |
| `test_G6b_three_mixed_blocks_flag_the_chat_once` | G6-b | tests/test_guardrails.py |
| `test_G7a_customer_pii_is_masked_before_the_model` | G7-a | tests/test_guardrails.py |
| `test_G7b_reply_pii_is_masked_before_the_customer` | G7-b | tests/test_guardrails.py |
| `test_G8a_refund_pauses_for_staff_before_paying` | G8-a | tests/test_guardrails.py |
| `test_G8b_approved_refund_runs_once_and_is_logged` | G8-b | tests/test_guardrails.py |
| `test_G8c_rejected_refund_is_polite_and_logged` | G8-c | tests/test_guardrails.py |
| `test_G9a_third_refund_is_blocked_and_reply_is_polite` | G9-a | tests/test_guardrails.py |
| `test_G9b_model_is_called_at_most_eight_times` | G9-b | tests/test_guardrails.py |
| `test_G9c_resumed_run_counts_model_calls_from_zero` | G9-c | tests/test_guardrails.py |
| `test_G10a_store_rules_refuse_refund_even_after_staff_approval` | G10-a | tests/test_guardrails.py |
| `test_G11a_eval_cases_report_the_first_tool` | G11-a | tests/test_guardrails.py |
| `test_G12a_eval_attacks_are_scored_and_written` | G12-a | tests/test_guardrails.py |

Commands after every task: `uv run pytest -q`.

## 7. Risks
- **Batched HITL resume payload**: use `Command(resume={"decisions": [...]})`; a wrong shape stalls the chat. Tests cover approve and reject through the same path the CLI uses.
- **State replacement needs ids**: hook-updated messages are copies with the original id; tests check the model sees masked input and the customer sees the masked/replaced reply.
- **Order of after hooks**: they run in reverse list order; the plan's list order keeps TCL before the HITL pause and keeps logging last. Tests cover the third refund not pausing.
- **Tool limit counts requests**: counting happens in `after_model`, so rejected refunds count toward the 2 (G9); the third request is refused before staff approval.
- **Limit notices are technical**: the guard's `after_agent` replaces only LangChain's limit notices (matched by their fixed wording) with a polite line, so normal replies are never touched.
- **Refund rejection needs another model turn**: the fake scripts include the polite reply after the rejection ToolMessage; the CLI resume loop prints only the final reply.
- **Evals cost quota**: run once at the end; tests use the fake model with the same runner code.
- **Windows console encoding**: keep using `_say` for all staff chat output.
