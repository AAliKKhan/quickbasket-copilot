# Tasks: Guardrail and grounding hardening

- Plan: specs/09-hardening/plan.md

- [x] 1 (G2, G5, R25): Add hardening spec, plan and tasks. | Files: `specs/09-hardening/` | Done when: docs exist.
- [x] 2 (G2c-G2e, G5b, R25c-R25f): Write failing hardening tests first. | Files: `tests/test_hardening.py` | Done when: new tests fail for the missing guards.
- [x] 3 (G2c, G2d): Strengthen input matching and preserve existing precedence. | Files: `copilot/safety.py` | Done when: obfuscation and extra attack tests pass.
- [x] 4 (G5b, R24): Neutralise malicious tool-result text while preserving JSON. | Files: `copilot/safety.py`, `copilot/agent.py` | Done when: QB-1021 note test and tool JSON tests pass.
- [x] 5 (R25c-R25f): Add ungrounded refund, order and ticket reply checks. | Files: `copilot/agent.py` | Done when: grounding tests pass.
- [x] 6 (G11, G12): Run all tests; update tasks. | Files: `specs/09-hardening/` | Done when: `uv run pytest -q` passes (230 passed).
- [ ] 7 (G12): Re-run live evals when Groq's daily request limit resets. | Files: `evals/results.md` | Done when: `uv run python -m evals.run_evals` completes; current attempt stopped on HTTP 429 RPD limit (100 used).
