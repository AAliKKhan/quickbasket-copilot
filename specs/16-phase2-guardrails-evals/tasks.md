# Tasks: Guardrails and evals (Phase 2 Feature 8)

- Plan: specs/16-phase2-guardrails-evals/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (G13, G14): Add offline tests for help-page injection sanitising and customer data scoping; update untrusted-text detection until both pass | Files: `copilot/safety.py`, `tests/test_phase2_guardrails_evals.py` | Done when: G13/G14 tests pass and existing guardrail tests still pass
- [ ] 2 (G15, G16, G17, G18): Add offline boundary tests for the 20-message window, 5-failure login lock, two refund calls per chat and API-key secrecy in assets, replies and logs | Files: `tests/test_phase2_guardrails_evals.py`, any needed guard fix | Done when: G15-G18 tests pass and existing tests still pass
- [ ] 3 (E1, E2, E3): Write offline runner tests for search scoring, handover scoring and attack scoring/report writing; implement `evals/run_phase2.py` | Files: `evals/run_phase2.py`, `tests/test_phase2_guardrails_evals.py` | Done when: all E1-E3 offline tests pass
- [ ] 4 (E1-E3, P7): Run the full offline suite, then run `uv run python -m evals.run_phase2` once with live settings and verify `evals/results_phase2.md` and `logs/evals_phase2.jsonl` | Files: `evals/results_phase2.md`, `logs/evals_phase2.jsonl` | Done when: full suite is green and live scores/replies are recorded without secrets
- [ ] Last: tick passing tasks and set spec status to Done when green | Files: `specs/16-phase2-guardrails-evals/*` | Done when: all tests pass and report exists
