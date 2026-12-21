# Tasks: Customer agent and backend (Phase 2 Feature 5)

- Plan: specs/13-phase2-customer-assistant/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (C1, C3): Write tests for `REASONS`, `detect_handover` priority/phrases and the ticket seam's create/duplicate/for_customer behaviour; implement the minimal `copilot/tickets.py` seam (in-memory desk for Feature 5; SQLite and staff/refund lifecycle stay in Feature 6) | Files: `copilot/tickets.py`, `tests/test_customer_agent.py` | Done when: handover and ticket seam tests pass offline
- [ ] 2 (A1, A3, A4, A5): Write tests and implement `load_customers`, `check_login`, `CustomerContext`, `CUSTOMER_TOOL_NAMES`, instructions and the eight runtime-bound tools (`search_help`, `get_my_orders`, `get_order`, `find_products`, `check_refund`, `request_refund`, `create_ticket`, `check_my_tickets`) | Files: `copilot/customer_agent.py`, `tests/test_customer_agent.py` | Done when: tool names, ownership masking, search sources and ticket triage/refund rules pass
- [ ] 3 (A5, A6, A9, C5, G9, G13, G14, G17, A12): Write memory/source/ticket/guardrail-limit/log tests and implement `build_customer_agent` and `chat_once` with customer middleware, per-chat memory thread IDs, refund call limit, model limit and customer logging | Files: `copilot/customer_agent.py`, `tests/test_customer_agent.py` | Done when: memory isolation, evidence capture and limits pass
- [ ] 4 (A1, A2, A8, A10, C1, C2, C5, C6, G15, G16, A11, A12): Write offline FastAPI customer route tests for health, login/logout, bearer auth, chat, tickets, CORS, handover-before-agent, footer-once, per-customer limits, locked IDs, safe errors and logs; then extend `create_app` while preserving Phase 1 routes and `staff_auth` | Files: `copilot/api.py`, `tests/test_customer_api.py` | Done when: all new API tests pass and all existing staff API tests still pass
- [ ] 5 (A12, P7): Run the full suite, tick only passing checks, update spec status to Done when green | Files: `specs/13-phase2-customer-assistant/*` | Done when: `uv run pytest -q` passes fully, including every Phase 1 and Feature 4 test
