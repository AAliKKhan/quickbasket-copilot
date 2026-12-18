# Tasks: Client change card (bonus)

- Plan: specs/05-change-card/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (Card-a to Card-d): Write the card tests and update the one old R10h test that now disagrees | Files: tests/test_store.py, tests/test_agent.py | Done when: the tests run and fail
- [x] 2 (Card-a, Card-b, Card-c): Add the electronics changed-mind rule and 3-day window to the store | Files: copilot/store.py | Done when: task 1 store tests pass
- [ ] 3 (Card-d): Add the change card update to the copilot instructions | Files: copilot/agent.py | Done when: task 1 agent test passes
- [ ] 4 (Bonus 2): Tick the client change card bonus in README | Files: README.md | Done when: all tests are green and `data/` is unchanged
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
