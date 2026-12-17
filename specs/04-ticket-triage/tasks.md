# Tasks: Ticket triage (bonus)

- Plan: specs/04-ticket-triage/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (R19 to R23): Write tests for the triage fields, order ID, safety words, legal words and summary | Files: tests/test_triage.py | Done when: the tests run and fail
- [x] 2 (R19 to R23): Build copilot/triage.py with TicketTriage, apply_priority_rules and triage_message | Files: copilot/triage.py | Done when: task 1 tests pass
- [ ] 3 (R19c, G11 bonus): Write tests for the triage command and the eval triage score | Files: tests/test_triage.py, tests/test_guardrails.py | Done when: the tests run and fail
- [ ] 4 (R19c, G11 bonus): Add the triage command to copilot/cli.py and triage scoring to evals/run_evals.py | Files: copilot/cli.py, evals/run_evals.py | Done when: task 3 tests pass
- [ ] 5 (G11 bonus): Run the real evals once, check the scores and update README with the triage score and bonus tick | Files: evals/results.md, README.md | Done when: cases at least 9 of 12, triage at least 9 of 12, attacks 10 of 10, and data/ is unchanged
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
