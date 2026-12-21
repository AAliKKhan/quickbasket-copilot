# Plan: Reply-time targets bonus (Phase 2)

- Spec: specs/18-phase2-bonus-reply-time-targets/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Keep stored ticket fields and every existing response shape unchanged. Add pure derived timing helpers beside `TicketDesk` that map priority to target hours, add those hours to `created_at`, compare the result with a current time, and return a small timing summary. Make `TicketDesk.open_tickets` accept an optional reference time for deterministic callers and sort currently overdue tickets before on-time tickets while keeping priority-descending then ticket-ID order inside each group. Use the same timing helper in the existing staff CLI list and detail commands so deadlines and overdue state are visible. Tests use fixed reference times and direct timestamp updates to cover boundaries without sleeping or calling live services.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/tickets.py` | Changed | Adds priority target table, timestamp/deadline/overdue/timing helpers and overdue-first open-ticket sorting |
| `copilot/cli.py` | Changed | Shows target hours, reply deadline and overdue state in `staff tickets` and `staff ticket` |
| `tests/test_phase2_reply_time_bonus.py` | New | Offline tests for targets, deadline math, overdue rules, sorting and CLI display |
| `specs/18-phase2-bonus-reply-time-targets/*` | New | Spec, plan and task tracking |

## 3. Data
- Priority target table: `urgent: 1`, `high: 4`, `normal: 24`, `low: 48` hours.
- No schema migration and no persisted field change. Timing is derived from existing `priority`, `created_at`, `status` and `staff_reply`.
- Derived timing summary shape:
  `{"reply_target_hours": int | None, "reply_due_at": str | None, "overdue": bool}`
- `reply_due_at` is an ISO 8601 timestamp with seconds. Unknown priorities or invalid creation timestamps return no target/deadline and `overdue: False`.
- Existing ticket `get()` and customer `for_customer()` dictionaries keep exactly their current fields.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `REPLY_TARGET_HOURS` | none | priority-to-hours mapping | RT1 |
| `reply_target_hours(priority)` | priority string | target hours or `None` for unknown priority | RT1, edge cases |
| `_parse_timestamp(value)` | stored timestamp string | timezone-aware or naive datetime, or `None` | edge cases |
| `_now_datetime()` | none | current datetime parsed from existing `_now()` text | RT2, deterministic tests |
| `_comparable_times(first, second)` | two datetimes | pair safe to compare when one is naive and one aware | edge cases |
| `reply_due_at(ticket)` | ticket dictionary | creation time plus target hours or `None` | RT1-b, edge cases |
| `is_overdue(ticket, now=None)` | ticket dictionary and optional reference datetime | `True` only for open/in-progress unreplied tickets at or after deadline | RT2, RT3 |
| `reply_timing(ticket, now=None)` | ticket dictionary and optional reference datetime | derived timing summary | RT5, edge cases |
| `TicketDesk.open_tickets(now=None)` | optional reference datetime | open ticket copies sorted overdue first, then priority descending, then ticket ID | RT4 |
| `_staff_tickets_command(desk)` | desk | existing one-line-per-ticket output with timing fields | RT5-a |
| `_staff_ticket_command(desk, ticket_id)` | desk and ticket ID | existing key/value output plus timing fields | RT5-b |

Implementation notes:
- `is_overdue` checks `status in ("open", "in_progress")`, checks that `staff_reply` is empty/None, then compares `now >= due` using `_comparable_times`.
- For mixed naive/aware values, convert the aware timestamp to the naive value's local timezone interpretation so comparisons do not raise `TypeError`.
- `_now_datetime()` parses `_now()` so existing tests and future callers that monkeypatch `_now` control both created times and overdue checks.
- `open_tickets` calls `is_overdue(ticket, now)` while sorting; the sort key puts overdue first (`0`), then existing `-PRIORITY_ORDER.index(priority)` and ticket ID.
- CLI line keeps existing fields and appends `| reply target: <hours>h | reply due: <timestamp> | overdue: yes|no` before the summary. Missing values render `-`.
- Detail view prints existing ticket fields first, then `reply_target_hours`, `reply_due_at` and `overdue` from `reply_timing`.

## 5. Screens
No screen changes. Staff terminal list and detail output gain timing information; customer web chat and My tickets views stay as they are because reply targets are internal staff guidance.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_RT1_target_hours_for_each_priority` | RT1-a | `tests/test_phase2_reply_time_bonus.py` |
| `test_RT1_due_at_is_created_time_plus_target` | RT1-b | `tests/test_phase2_reply_time_bonus.py` |
| `test_RT2_overdue_boundary_and_in_progress_with_or_without_reply` | RT2-a, RT2-b | `tests/test_phase2_reply_time_bonus.py` |
| `test_RT3_waiting_resolved_closed_and_replied_tickets_are_not_overdue` | RT3-a | `tests/test_phase2_reply_time_bonus.py` |
| `test_RT4_open_tickets_place_overdue_first_and_keep_group_order` | RT4-a, RT4-b | `tests/test_phase2_reply_time_bonus.py` |
| `test_RT5_cli_tickets_show_timing_and_overdue_first` | RT5-a | `tests/test_phase2_reply_time_bonus.py` |
| `test_RT5_cli_ticket_detail_shows_timing_fields` | RT5-b | `tests/test_phase2_reply_time_bonus.py` |
| `test_RT6_existing_ticket_shapes_and_helpers_are_unchanged` | RT6-a, edge cases | `tests/test_phase2_reply_time_bonus.py` |
| Full existing suite | RT7-a | `tests/` |

## 7. Risks
- Adding timing keys to ticket dictionaries would break exact-field contracts; keep timing in separate derived dictionaries only.
- Sorting overdue before everything can alter existing on-time ordering if the overdue check is wrong; only genuinely overdue open/in-progress unreplied tickets may move.
- Wall-clock-dependent tests can flake at minute boundaries; inject fixed `now` values or monkeypatch `_now` and use explicit stored timestamps.
- Existing CLI tests search fragments, not exact lines, but keep all old fields and wording in place.
- `_now` remains the single clock seam; do not introduce global mutable state.
