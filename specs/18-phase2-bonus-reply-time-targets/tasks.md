# Tasks: Reply-time targets bonus (Phase 2)

- Plan: specs/18-phase2-bonus-reply-time-targets/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (RT1-RT4): Add failing offline tests for target hours, deadline math, overdue boundaries/statuses, safe timestamp handling and overdue-first ordering; implement the derived timing helpers and `open_tickets` sorting in `copilot/tickets.py` | Files: `tests/test_phase2_reply_time_bonus.py`, `copilot/tickets.py` | Done when: ticket timing/order tests pass and existing ticket tests stay green
- [x] 2 (RT5): Add failing CLI tests for timing columns, overdue-first list and detail timing fields; update the staff list/detail commands in `copilot/cli.py` | Files: `tests/test_phase2_reply_time_bonus.py`, `copilot/cli.py` | Done when: CLI timing tests pass and existing CLI tests stay green
- [x] 3 (RT6-RT7): Run the full offline suite and verify no unrelated dirty files or secrets are staged | Files: `tests/` | Done when: `uv run pytest` passes completely
- [x] Last: tick passing tasks and set spec status to Done when green | Files: `specs/18-phase2-bonus-reply-time-targets/*` | Done when: all tests pass and docs are complete
