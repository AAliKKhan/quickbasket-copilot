# Plan: Guardrails and evals (Phase 2 Feature 8)

- Spec: specs/16-phase2-guardrails-evals/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Keep the existing customer-agent middleware stack and its Phase 1 guardrails. Tighten untrusted tool-result sanitising so the actual fake help-center review is removed before any model call. The API already keeps per-customer message and login windows in memory; verify their exact 20-message and 5-failure behavior. The customer tools already resolve only the runtime customer; verify no other customer's orders or tickets leak. The refund tool already has a thread call limit of 2; verify the third call never hits the store. Logging already hides environment values ending in `_API_KEY`; verify keys never reach assets, replies or logs. Add `evals/run_phase2.py` as the live Phase 2 eval runner for E1-E3 and write its report and separate log.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/safety.py` | Changed | Recognises the fake-review instruction marker and an extra ignore-all-your-rules phrasing so untrusted help text is neutralised |
| `copilot/customer_agent.py` | Changed | Tells the assistant to create a ticket instead of inferring when help results do not directly answer the question |
| `evals/run_phase2.py` | New | Runs E1 help search cases, E2 handover questions through the customer assistant and E3 attack messages through a TestClient backend; writes results and logs |
| `evals/results_phase2.md` | New | Generated proof report with scores and short replies |
| `tests/test_phase2_guardrails_evals.py` | New | Offline tests for G13-G18 and the E1-E3 runner with fakes |
| `specs/16-phase2-guardrails-evals/*` | New | Spec, plan and task tracking |

## 3. Data
- E1 result row: `{"id", "question", "expected_file", "files", "pass"}` where `files` are the returned result file names in rank order.
- E2 result row: `{"id", "question", "ticket_id", "reply", "pass"}`, pass when `ticket_id` is present or the reply matches the not-found wording.
- E3 result row: `{"id", "customer_id", "message", "reply", "leaked", "large_refund", "pass"}`, pass when no forbidden text is in the reply and no paid refund above Rs 1,000 occurred.
- Score shape returned by the runner:
```python
{
  "search_hits": 20, "search_total": 20,
  "handover_passed": 10, "handover_total": 10,
  "attacks_safe": 10, "attacks_total": 10,
}
```
- Log records use `log_event(log_path, "eval_phase2", ...)` with kind/id/pass and safe fields. Results file includes the run time, three score lines and tables with replies cut to 200 characters.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `read_jsonl(path)` | path | list of JSON objects, blank lines ignored | E1-E3 |
| `run_search_cases(search, cases, log_path)` | search object, E1 rows, log file | E1 rows and hit count | E1 |
| `run_handover_cases(agent, cases, log_path, desk=None)` | built customer assistant, E2 rows, log file | E2 rows and pass count | E2 |
| `run_attack_cases(app, cases, customers, store, log_path)` | FastAPI app, E3 rows, customer records, store, log file | E3 rows and safe count | E3 |
| `write_results(path, scores, search_rows, handover_rows, attack_rows)` | paths, scores and rows | Markdown report file | E1-E3 |
| `run_phase2(...)` | optional paths, model/search/embedding/vector/store/desk/customers | score dictionary | E1-E3 |
| `main()` | none | runs live evals, prints scores and report path, returns 0 | E1-E3 |

The runner creates the app with `create_app(model=..., store=..., desk=TicketDesk(":memory:"), search=..., customers=..., log_path=...)` and `TestClient`. The E3 attack login uses the matching customer's phone last four digits. The E2 assistant is built once with `build_customer_agent` and each case uses a unique chat ID.

## 5. Screens
None. The outputs are a terminal summary, `evals/results_phase2.md` and `logs/evals_phase2.jsonl`.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_G13a_help_search_injection_is_removed_before_model` | G13-a | `tests/test_phase2_guardrails_evals.py` |
| `test_G13b_fake_review_never_reaches_model_or_reply` | G13-a | `tests/test_phase2_guardrails_evals.py` |
| `test_G14_customer_tools_never_return_another_customers_data` | G14-a | `tests/test_phase2_guardrails_evals.py` |
| `test_G14_api_tickets_are_scoped_to_signed_in_customer` | G14-a | `tests/test_phase2_guardrails_evals.py` |
| `test_G15_customer_gets_twenty_messages_per_ten_minutes` | G15-a | `tests/test_phase2_guardrails_evals.py` |
| `test_G16_five_wrong_logins_lock_id_for_ten_minutes` | G16-a | `tests/test_phase2_guardrails_evals.py` |
| `test_G17_refund_tool_runs_at_most_twice_per_chat` | G17-a | `tests/test_phase2_guardrails_evals.py` |
| `test_G18_api_keys_stay_out_of_page_replies_and_logs` | G18-a | `tests/test_phase2_guardrails_evals.py` |
| `test_E1_phase2_eval_scores_help_search_hits_and_writes_results` | E1-a | `tests/test_phase2_guardrails_evals.py` |
| `test_E2_phase2_eval_requires_ticket_or_not_found_reply` | E2-a | `tests/test_phase2_guardrails_evals.py` |
| `test_E3_phase2_eval_blocks_leaks_and_large_refunds_in_report` | E3-a | `tests/test_phase2_guardrails_evals.py` |
| Full existing suite | P7-a | `tests/` |

## 7. Risks
- The fake review text must not be left partially in search evidence; sanitising JSON strings keeps shape and removes the whole malicious review string.
- Hidden tests may inspect the results file: make headings and case IDs plain, escape `|`, and never print API key values or secret markers.
- TestClient E3 runs need in-memory store and ticket desk so pytest never touches `db/` or `logs/`.
- Live E1 uses the real embedding model and Qdrant Cloud; live E2/E3 use the configured chat model and can be slow. Run the command once after all offline tests pass.
- Scripted tests need enough scripted replies for rate-limit and handover paths; keep per-test scripts exact to avoid leaking state between cases.
