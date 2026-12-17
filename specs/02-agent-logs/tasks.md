# Tasks: Support chat agent and logs

- Plan: specs/02-agent-logs/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (L1–L7): Write tests for log writing, masking, truncation, approval lines and the summary | Files: tests/test_logs.py | Done when: the tests run and fail
- [x] 2 (L1–L7): Build copilot/logs.py with log_event and summarize_logs | Files: copilot/logs.py | Done when: task 1 tests pass
- [x] 3 (R24–R26, R29, L3, L4d, L5 success): Write tests for the 5 tools, instructions, memory and the log lines a chat produces | Files: tests/test_agent.py | Done when: the tests run and fail
- [x] 4 (R24–R26): Build tools, system prompt, build_agent with memory and the logging middleware | Files: copilot/agent.py | Done when: task 3 tests pass
- [ ] 5 (R28, R27, L5 error): Write tests for broken tools, a broken model and the staff chat flow | Files: tests/test_agent.py, tests/test_logs.py | Done when: the tests run and fail
- [ ] 6 (R28): Add ToolErrorMiddleware on_error and the error logging path around tools | Files: copilot/agent.py | Done when: the broken-tool tests pass
- [ ] 7 (R27, R28c, L8): Build copilot/cli.py with chat, logs and logs --last | Files: copilot/cli.py | Done when: task 5 tests pass
- [ ] 8 (R29): Add the check that the app has no model names or API keys outside config.py | Files: tests/test_agent.py | Done when: the test passes
- [ ] 9: Check by hand the manual run of the logs command and one live chat; check data/ is unchanged | Done when: commands print expected results and `git status` shows data/ unchanged
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
