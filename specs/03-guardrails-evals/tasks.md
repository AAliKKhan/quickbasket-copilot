# Tasks: Guardrails and evals

- Plan: specs/03-guardrails-evals/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (G1, G2, G3 reply): Write tests for check_input and the exact block reply | Files: tests/test_guardrails.py | Done when: the tests run and fail
- [x] 2 (G1, G2): Add check_input, the jailbreak phrase list and the guardrail reply to safety.py | Files: copilot/safety.py | Done when: task 1 tests pass
- [x] 3 (G3, G4, G6, G7, G5): Write agent tests for input blocks, strikes and one ticket, the leak guard, PII both ways and the security prompt | Files: tests/test_guardrails.py | Done when: the tests run and fail
- [x] 4 (G3 to G7): Build the guardrail and PII middleware and add the G5 rules and secret line to the prompt | Files: copilot/agent.py | Done when: task 3 tests pass
- [ ] 5 (G8, G9): Write agent tests for the refund pause, approve/reject, the 2-refund limit, the 8-model-call limit and the polite stop | Files: tests/test_guardrails.py | Done when: the tests run and fail
- [ ] 6 (G8, G9): Add HITL for issue_refund, the tool call limit, the model call limit and the polite limit reply to build_agent | Files: copilot/agent.py | Done when: task 5 tests pass
- [ ] 7 (G8, L6): Write tests for the staff approval prompt, resume and approval log in the chat | Files: tests/test_guardrails.py | Done when: the tests run and fail
- [ ] 8 (G8, L6): Add the approval prompt, resume loop and approval logging to the staff chat | Files: copilot/cli.py | Done when: task 7 tests pass
- [ ] 9 (G11, G12): Write tests for the eval runner scoring and report helpers | Files: tests/test_guardrails.py | Done when: the tests run and fail
- [ ] 10 (G11, G12): Build evals/run_evals.py and write evals/results.md | Files: evals/run_evals.py, evals/results.md | Done when: task 9 tests pass
- [ ] 11: Run the real evals once and check the scores; try one live chat with an approved refund and one with a rejected refund; check data/ is unchanged | Done when: evals meet the targets and `git status` shows data/ unchanged
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
