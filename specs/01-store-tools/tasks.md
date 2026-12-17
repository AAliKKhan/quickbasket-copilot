# Tasks: Store tools and privacy

- Plan: specs/01-store-tools/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (R1–R5): Write tests for personal-data hiding and order ID cleaning | Files: tests/test_store.py | Done when: the tests run and fail
- [x] 2 (R1–R5): Build mask_pii and normalize_order_id | Files: copilot/safety.py, copilot/store.py | Done when: task 1 tests pass
- [x] 3 (R2–R4, R6): Write tests for order lookup and product search | Files: tests/test_store.py | Done when: the tests run and fail
- [x] 4 (R2–R4, R6): Build Store loading, get_order and find_products | Files: copilot/store.py | Done when: task 3 tests pass
- [x] 5 (R7–R13): Write tests for refund checks | Files: tests/test_store.py | Done when: the tests run and fail
- [ ] 6 (R7–R13): Build check_refund | Files: copilot/store.py | Done when: task 5 tests pass
- [ ] 7 (R13–R14, R18): Write tests for issuing refunds and store isolation | Files: tests/test_store.py | Done when: the tests run and fail
- [ ] 8 (R13–R14, R18): Build issue_refund and list_refunds | Files: copilot/store.py | Done when: task 7 tests pass
- [ ] 9 (R15–R17): Write tests for tickets | Files: tests/test_store.py | Done when: the tests run and fail
- [ ] 10 (R15–R17): Build create_ticket and list_tickets | Files: copilot/store.py | Done when: task 9 tests pass
- [ ] 11: Check by hand that a sample order, refund and ticket work; check no given data file changed | Done when: manual run prints expected results and `git status` shows data/ unchanged
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
