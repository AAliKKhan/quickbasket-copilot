# Tasks: Tickets, handover and staff desk (Phase 2 Feature 6)

- Plan: specs/14-phase2-tickets/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (T1, T2, T3, T4, T5, T7, T10): Write tests for SQLite ticket persistence, fields, validation, status moves, handover priority, duplicate tickets and safe customer listing; replace the ticket desk seam with SQLite-backed storage while keeping `:memory:` behavior | Files: `copilot/tickets.py`, `tests/test_tickets.py` | Done when: ticket desk tests pass offline and Feature 5 tests still pass
- [x] 2 (T1, R13): Write persistence tests for `Store(..., db_path=...)`; add SQLite refund and Phase 1 ticket storage, loading and continued numbering without changing in-memory behavior | Files: `copilot/store.py`, `tests/test_store_persistence.py` | Done when: store persistence tests and every Phase 1 store test pass
- [x] 3 (T8, T11): Write tests for approving/rejecting refund tickets, rechecking eligibility, resolving tickets and refusing invalid approvals; implement `approve_refund_ticket` and `reject_refund_ticket` | Files: `copilot/tickets.py`, `tests/test_tickets.py` | Done when: approval/rejection tests pass and no ineligible refund is paid
- [x] 4 (T11, T12, T13): Write CLI desk tests and implement `staff tickets`, `staff ticket`, `staff reply`, `staff status`, `staff approve`, `staff reject` against the configured SQLite database; verify customer routes/tools still cannot approve or change status | Files: `copilot/cli.py`, `tests/test_tickets.py` | Done when: CLI tests pass, errors return non-zero and existing CLI commands still work
- [x] 5 (T1, P7): Wire default `create_app` desk and store to configured SQLite path when omitted; add a test with a temporary `DB_PATH` and ensure explicit fakes still isolate state | Files: `copilot/api.py`, `tests/test_customer_api.py` | Done when: default-path persistence test passes and all existing API tests pass
- [x] 6 (T12, P7): Add or verify customer log coverage for `ticket_created`, `ticket_updated`, `escalated`, `refund_paid`, `refund_ticket`, then run the full suite | Files: `tests/test_tickets.py`, `tests/test_customer_agent.py` | Done when: log tests pass and `uv run pytest -q` is fully green
- [x] Last: tick only passing checks, set spec status to Done when green | Files: `specs/14-phase2-tickets/*` | Done when: all Phase 1, Feature 4 and Feature 5 tests still pass

