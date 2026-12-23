# Plan: Tickets, handover and staff desk (Phase 2 Feature 6)

- Spec: specs/14-phase2-tickets/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Replace the Feature 5 in-memory `TicketDesk` storage with SQLite-backed storage behind the same public methods, keeping `:memory:` behavior. Add optional `db_path` persistence to `Store` for refunds and Phase 1 tickets in separate tables so both can share the configured database file. Keep triage and customer ownership rules in `customer_agent.py`/`store.py`, and make the staff desk a small CLI command group over `TicketDesk`, `approve_refund_ticket` and `reject_refund_ticket`. `api.py` defaults its desk and store to `DB_PATH` when not supplied, while tests pass temporary or in-memory paths. All existing Feature 5 and Phase 1 tests stay unchanged.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/tickets.py` | Changed | SQLite `TicketDesk` with persisted ticket fields, numbering, duplicates, notes, replies, statuses and triage fields; `approve_refund_ticket`, `reject_refund_ticket`; existing reason/status/handover constants preserved |
| `copilot/store.py` | Changed | `Store(data_dir="data", today=None, db_path=None)` persists refunds and Phase 1 tickets in SQLite when `db_path` is given; loads them and continues numbering on reopen; unchanged in-memory behavior otherwise |
| `copilot/api.py` | Changed | Defaults `desk` to `TicketDesk(DB_PATH)` and `store` to `Store(db_path=DB_PATH)` only when callers pass `None`; explicit fakes and Phase 1 compatibility untouched |
| `copilot/cli.py` | Changed | Adds `staff tickets`, `staff ticket`, `staff reply`, `staff status`, `staff approve`, `staff reject` using the configured database file |
| `tests/test_tickets.py` | New | Offline tests for T1–T13 ticket desk, refund approval/rejection, persistence and CLI desk |
| `tests/test_store_persistence.py` | New | Offline tests for `Store(..., db_path=...)` persistence and R13 recheck after reopen |
| `specs/14-phase2-tickets/*` | Changed | Spec, plan and task tracking |

## 3. Data
Ticket dictionary (T2):
```python
{
    "ticket_id": "T-0001",
    "customer_id": "C-101",
    "order_id": "QB-1001",
    "category": "refund",
    "priority": "high",
    "status": "open",
    "reason": "refund_review",
    "summary": "Refund review for order QB-1001, item G-201.",
    "chat_summary": "Customer: my item was damaged",
    "created_at": "2026-12-21T10:00:00",
    "updated_at": "2026-12-21T10:00:00",
    "staff_reply": None,
    "internal_note": "",
    "language": "english",
    "needs_human": True,
    # Refund tickets only:
    "sku": "G-201",
    "amount": 2350,
    "refund_reason": "damaged",
}
```
SQLite tables:
- `tickets` in the desk database: all T2 fields plus numeric `number` and nullable refund columns.
- `refunds` in the store database: `refund_id`, `order_id`, `sku`, `reason`, `amount` plus insertion sequence.
- `store_tickets` in the store database: `ticket_id`, `summary`, `category`, `priority`, `order_id` plus insertion sequence.

Both SQLite stores create parent folders, use committed transactions and a connection-safe lock. `:memory:` stays supported.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `TicketDesk(db_path=":memory:")` | DB file path or memory sentinel | Desk with persisted tickets | T1 |
| `desk.create(...)` | Customer ID, reason, summary, category, priority, order ID, chat summary, refund dict | `{"ok": True, "ticket_id", "status", "existing": bool}` or `{"ok": False, "error"}` | T2, T4, T7 |
| `desk.get(ticket_id)` | Normalized-like ticket ID | Full ticket dict or `None` | T2 |
| `desk.for_customer(customer_id)` | Customer ID | Own tickets with only `ticket_id`, `status`, `summary`, `order_id`, `staff_reply` | T10 |
| `desk.open_tickets()` | none | Tickets not resolved/closed sorted urgent/high/normal/low then oldest first | T11 |
| `desk.set_status(ticket_id, status)` | Ticket ID, new status | `{"ok": True}` or `{"ok": False, "error"}` following T3 moves | T3 |
| `desk.reply(ticket_id, text)` | Ticket ID, staff text | Saves staff reply, sets `waiting_on_customer`, updates timestamp | T11 |
| `desk.add_note(ticket_id, text)` | Ticket ID, note text | Appends masked note, updates timestamp | T7 |
| `desk.set_triage(ticket_id, language, needs_human)` | Ticket ID, triage fields | Persists stored triage fields | T6 |
| `approve_refund_ticket(desk, store, ticket_id)` | Desk, store, ticket ID | Rechecks via `store.issue_refund`; on success resolves ticket and returns `{"ok": True, "refund_id", "amount"}`; else `{"ok": False, "error"}` and no payment | T8, T11 |
| `reject_refund_ticket(desk, ticket_id, reason)` | Desk, ticket ID, reason | Saves staff reply and resolves ticket; returns `{"ok": True}` or `{"ok": False, "error"}` | T11 |
| `Store(data_dir="data", today=None, db_path=None)` | Existing inputs plus optional SQLite path | Persisted refunds and Phase 1 tickets when path is provided | T1, P7 |
| `python -m copilot.cli staff ...` | ticket ID, text, status, reason | Prints readable ticket desk output; returns non-zero on errors | T11 |

Default `DB_PATH` is `db/quickbasket.db`. Ticket IDs use `T-%04d`; refund reviews store the eligible amount from the customer refund check.

## 5. Screens
No web screen in this feature. Terminal output formats:
- `staff tickets` prints each open ticket with ticket ID, priority, status, category, customer ID, order ID and summary, urgent first then oldest.
- `staff ticket T-0001` prints all ticket fields as `field: value` lines.
- `staff reply T-0001 "text"` prints the ticket ID and new status.
- `staff status T-0001 resolved` prints the ticket ID and new status.
- `staff approve T-0001` prints the refund ID, amount and resolved status, or the refusal reason.
- `staff reject T-0001 "reason"` confirms the rejection reply and resolved status.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_T1_ticketdesk_persists_tickets_and_numbering_across_reopen` | T1-a | `tests/test_tickets.py` |
| `test_T1_store_persists_refunds_and_phase1_tickets_across_reopen` | T1-b | `tests/test_store_persistence.py` |
| `test_T1_store_reopen_still_refuses_already_refunded_line` | T1-b | `tests/test_store_persistence.py` |
| `test_T2_ticket_has_all_fields_and_refund_fields` | T2-a | `tests/test_tickets.py` |
| `test_T2_chat_summary_is_masked_and_cut_to_500_chars` | T2-a | `tests/test_tickets.py` |
| `test_T2_create_rejects_bad_summary_category_priority_and_order` | T2-b | `tests/test_tickets.py` |
| `test_T3_status_moves_follow_table_and_refuse_invalid_moves` | T3-a | `tests/test_tickets.py` |
| `test_T4_T5_reasons_priority_and_person_phrases_unchanged` | T4-a, T5-a | `tests/test_tickets.py` |
| `test_T7_duplicate_open_ticket_returns_existing_and_adds_masked_note` | T7-a | `tests/test_tickets.py` |
| `test_T7_different_order_or_reason_without_order_creates_new_ticket` | T7-b | `tests/test_tickets.py` |
| `test_T10_for_customer_is_scoped_and_returns_only_safe_fields` | T10-a | `tests/test_tickets.py` |
| `test_T11_open_tickets_are_urgent_first_then_oldest_first` | T11-a | `tests/test_tickets.py` |
| `test_T11_approve_refund_ticket_pays_once_and_resolves` | T11-b | `tests/test_tickets.py` |
| `test_T11_approve_refund_ticket_refuses_when_no_longer_eligible` | T11-b | `tests/test_tickets.py` |
| `test_T11_reject_refund_ticket_saves_reply_and_resolves` | T11-c | `tests/test_tickets.py` |
| `test_T11_staff_cli_commands_work_against_temporary_database` | T11-d | `tests/test_tickets.py` |
| `test_T11_staff_cli_errors_return_nonzero` | T11-d | `tests/test_tickets.py` |
| `test_T11_reply_sets_waiting_on_customer_and_ticket_shows_all_details` | T11 | `tests/test_tickets.py` |
| `test_A8_api_uses_configured_sqlite_path_for_default_desk_and_store` | T1, P7 | `tests/test_customer_api.py` |
| Full existing suite | P7 | `tests/` |

## 7. Risks
- SQLite path handling on Windows: test with `tmp_path` paths and `:memory:`; never touch the real `db/` in tests.
- Store and TicketDesk may share one DB file in production: keep separate table names and avoid shared ticket IDs.
- Existing Feature 5 tests expect exact in-memory behavior and fields; preserve return shapes and errors.
- Approving refunds must never pay when ticket status is already resolved/closed or when the item became ineligible; recheck before changing status.
- CLI tests must monkeypatch `DB_PATH` or pass a temporary setting so no real database is created.
- Staff CLI output must remain stable enough for checks while including all ticket details.
- Masking notes and chat summaries with existing `mask_pii` avoids logging or storing raw personal data.
