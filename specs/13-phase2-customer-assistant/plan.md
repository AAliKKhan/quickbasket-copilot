# Plan: Customer agent and backend (Phase 2 Feature 5)

- Spec: specs/13-phase2-customer-assistant/spec.md
- Feature branch: feature/phase2-05-customer-assistant

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Add a customer-facing agent in `copilot/customer_agent.py` with eight tools bound to a `ToolRuntime[CustomerContext]`, customer-specific instructions and the Phase 1 guardrail/logging/PII middleware behaviour reused or adapted. Tools serialize their results as JSON and mutate the per-call context with sources and ticket facts so `chat_once` returns only evidence from the current message. Add a small `copilot/tickets.py` seam (`REASONS`, `STATUSES`, `MOVES`, `detect_handover`, and the in-memory ticket operations needed by Feature 5). Feature 6 will replace the in-memory desk with SQLite persistence and finish the staff/refund ticket lifecycle.

Extend `copilot/api.py` without breaking Phase 1: keep the staff routes and `staff_auth` compatibility, add `/api/health`, `/api/login`, `/api/logout`, `/api/chat` and `/api/tickets`, bearer customer tokens, CORS for the configured frontend origin, per-customer in-memory login/chat rate limits and handover before the agent. All new tests use fakes and stay offline.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/tickets.py` | New | Feature 5 seam: `REASONS`, `STATUSES`, `MOVES`, `detect_handover()` and a minimal in-memory `TicketDesk` (`create`, `get`, `for_customer`, `open_tickets`, `add_note`, `reply`, `set_status`) used until Feature 6 adds SQLite and refund-ticket actions |
| `copilot/customer_agent.py` | New | `load_customers`, `check_login`, `CustomerContext`, `CUSTOMER_TOOL_NAMES`, customer tools, instructions, middleware, `build_customer_agent`, `chat_once` |
| `copilot/api.py` | Changed | Phase 2 customer auth/routes/CORS/rate limits/handover reply decoration while preserving all Phase 1 routes and signatures |
| `tests/test_customer_agent.py` | New | Offline customer agent, tools, ownership, handover, triage, refund, memory and logging tests |
| `tests/test_customer_api.py` | New | Offline FastAPI customer login/logout/health/chat/tickets/CORS/rate-limit/error tests plus Phase 1 compatibility checks |
| `specs/13-phase2-customer-assistant/*` | New | Spec, plan and task tracking |

## 3. Data
Customers are loaded from `data/customers.json` as `{customer_id: customer}`:
```python
{
    "C-101": {
        "customer_id": "C-101",
        "name": "Ayesha Khan",
        "phone": "0300-1234567",
        "area": "Gulshan",
        "order_ids": ["QB-1001", "QB-1002"],
    }
}
```
Customer login check: trim both inputs, accept only when the ID exists and the last four characters of the phone equal the trimmed `last4` (string compare, leading zeros kept).

Runtime context:
```python
@dataclass
class CustomerContext:
    customer_id: str
    sources: list[str] = field(default_factory=list)
    ticket: dict[str, str] | None = None
```
`chat_once` result:
```python
{"reply": "Your order QB-1001 was delivered.", "sources": ["Refund policy — ..."], "ticket": None}
```
Ticket context value: `{"ticket_id": "T-0001", "status": "open"}`.

Ticket seam data (Feature 5 subset):
```python
REASONS = {
    "not_found": "normal",
    "asked_for_human": "normal",
    "refund_review": "high",
    "safety": "urgent",
    "legal": "high",
    "chat_flagged": "high",
    "tool_error": "normal",
}
```
`TicketDesk` stores dicts with T2 fields; `for_customer` returns only `ticket_id`, `status`, `summary`, `order_id`, `staff_reply`.

## 4. Functions and routes
| Function / route | Input | Output | Rules |
|---|---|---|---|
| `load_customers(path="data/customers.json")` | JSON path | `{customer_id: dict}` | A3 |
| `check_login(customers, customer_id, last4)` | loaded customers, ID, digits | `bool` | A1 |
| `CustomerContext(customer_id)` | customer ID | dataclass | A3, A6 |
| `CUSTOMER_TOOL_NAMES` | none | the 8 tool names | A4 |
| `build_customer_agent(model, store, desk, search, customers, checkpointer=None, log_path="logs/copilot.jsonl")` | fakes or real dependencies | LangChain agent with `context_schema=CustomerContext` | A4, A5, A6, G9, G13, G14, G17 |
| `chat_once(agent, customer_id, chat_id, message)` | agent, customer, chat, message | `{"reply", "sources", "ticket"}` | A6, A9 |
| `search_help(query)` | query | `search.search(query)` serialized; adds found source labels to the call context | A5, A9 |
| `get_my_orders()` | none | JSON list of own `order_id`, `placed_on`, `status`, `total` | A3, A7 |
| `get_order(order_id)` | order ID | own Phase 1 order JSON, else `"No order found with ID X."` | A3, A7 |
| `find_products(query)` | query | Phase 1 product list JSON | A4 |
| `check_refund(order_id, sku, reason)` | order ID, SKU, reason | Phase 1 refund check JSON; other customer's order behaves as unknown | A3, A7, C4 |
| `request_refund(order_id, sku, reason)` | order ID, SKU, reason | `paid`, `ticket` or `refused` shape | C4, G17, A12 |
| `create_ticket(summary, reason, order_id=None)` | summary, reason, optional order | desk result JSON after triage; updates ticket context | C1, C2, C3 |
| `check_my_tickets()` | none | `desk.for_customer(customer_id)` | C6 |
| `detect_handover(text)` | message | `"safety"`, `"legal"`, `"asked_for_human"` or `None` | C1 |
| `TicketDesk.create(...)` | T2 subset | `{"ok", "ticket_id", "status", "existing"}` or `{"ok": False, "error"}` | C2, C3 |
| `GET /api/health` | none | `{"status": "ok"}` | A8 |
| `POST /api/login` | `customer_id`, `last4` | token, ID, name; 401 identical wrong message; 429 when locked | A1, A2, G16, A12 |
| `POST /api/logout` | bearer token | `{"ok": true}`; token invalid after | A2 |
| `POST /api/chat` | bearer token, `chat_id`, `message` | `{"chat_id", "reply", "sources", "ticket"}`; 401/429 as specified | A2, A9, A11, C1, C5, G15 |
| `GET /api/tickets` | bearer token | `{"tickets": [...]}` own only | A2, C6 |

Middleware order: log, guardrails (input block/3-strike ticket, prompt leak, tool sanitize, ungrounded refund/ticket/order-claim checks), PII masking, `ModelCallLimitMiddleware(run_limit=8)`, `ToolCallLimitMiddleware(tool_name="request_refund", thread_limit=2)`, tool-error handling. Customer guardrail evidence accepts `get_my_orders`, `get_order`, `request_refund` and `create_ticket` results and existing desk tickets for the customer. Tool errors log `where="tool:<name>"` and return a polite tool message; help-search failure returns the search error dict and turns into a safe reply (and optional `tool_error` ticket is not automatic unless the agent asks).

API chat flow: authenticate, check/record G15, detect handover and create/reuse the matching ticket before the agent (safety → urgent, legal → high, asked_for_human → normal; triage each new ticket), run `chat_once`, merge tool ticket/context ticket with handover ticket, append the T9 footer once, return sources from this message. Model/help/tool exceptions return a safe apology and offer; the app remains usable. Chat state, sessions, limits and counters live on the app instance.

## 5. Screens
None. Feature 7 builds the customer web chat. `/api/health` and `/docs` are the developer check surfaces.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_A1_check_login_accepts_only_correct_id_and_last4_digits` | A1-b | `tests/test_customer_agent.py` |
| `test_A4_customer_agent_binds_exactly_eight_tools` | A4-a | `tests/test_customer_agent.py` |
| `test_A5_instructions_and_tool_binding_cover_customer_rules` | A5-a | `tests/test_customer_agent.py` |
| `test_A7_get_order_and_check_refund_hide_other_customers_orders` | A7-a | `tests/test_customer_agent.py` |
| `test_A9_search_help_sources_and_ticket_come_from_current_message` | A9-a | `tests/test_customer_agent.py` |
| `test_A6_chat_memory_is_scoped_by_customer_and_chat` | A6-a | `tests/test_customer_agent.py` |
| `test_C1_detect_handover_priority_and_asked_for_human_phrases` | C1-a | `tests/test_customer_agent.py` |
| `test_C2_create_ticket_triages_and_keeps_higher_priority` | C2-a | `tests/test_customer_agent.py` |
| `test_C2_triage_failure_keeps_ticket_with_reason_defaults` | C2-a | `tests/test_customer_agent.py` |
| `test_C3_duplicate_open_ticket_is_reused_with_note` | C3-a | `tests/test_customer_agent.py` |
| `test_C4_request_refund_refused_paid_and_over_1000_ticket` | C4-a | `tests/test_customer_agent.py` |
| `test_C4_request_refund_other_customers_order_is_unknown` | A7-a, C4-a | `tests/test_customer_agent.py` |
| `test_G17_third_request_refund_call_in_chat_is_limited` | G17-a | `tests/test_customer_agent.py` |
| `test_C6_check_my_tickets_returns_only_safe_fields` | C6-a | `tests/test_customer_agent.py` |
| `test_A12_customer_log_lines_include_customer_id_and_no_token` | A12-a | `tests/test_customer_agent.py` |
| `test_A8_health_login_logout_chat_and_tickets_flow` | A1-a, A2-a, A8-a | `tests/test_customer_api.py` |
| `test_A10_cors_allows_only_configured_frontend_origin` | A10-a | `tests/test_customer_api.py` |
| `test_C1_api_creates_handover_ticket_before_agent_reply` | C1-a, C5-a | `tests/test_customer_api.py` |
| `test_C5_api_ticket_footer_is_appended_once` | C5-a | `tests/test_customer_api.py` |
| `test_C6_api_tickets_lists_only_logged_in_customer_tickets` | C6-a | `tests/test_customer_api.py` |
| `test_G15_chat_limit_is_per_customer` | G15-a | `tests/test_customer_api.py` |
| `test_G16_wrong_logins_lock_customer_id_for_ten_minutes` | G16-a | `tests/test_customer_api.py` |
| `test_A11_model_error_returns_safe_reply_and_app_stays_usable` | A11-a | `tests/test_customer_api.py` |
| `test_A11_broken_help_search_returns_safe_reply` | A11-a | `tests/test_customer_api.py` |
| `test_A12_api_logs_events_with_customer_id_and_no_token` | A12-a, L1-a | `tests/test_customer_api.py` |
| `test_phase1_staff_api_still_works` | P7-a, A8-a | `tests/test_customer_api.py` |
| Full existing Phase 1 suite and Feature 4 suite | P7-a | `tests/` |

## 7. Risks
- Hidden tests pass fakes for `desk`, `search`, `store`, `customers` and a `ScriptedChatModel`; avoid requiring real credentials or creating Qdrant until a dependency is actually needed.
- Triage consumes a scripted model item and uses structured output; keep ticket tests' scripts aligned and avoid calling triage for an already existing duplicate ticket.
- The Phase 1 `create_app` call style uses named `staff_auth`; preserve positional compatibility for existing callers where possible by adding Phase 2 optional arguments before `staff_auth` and keeping the default log path.
- Customer middleware must not copy Phase 1 staff refund-approval assumptions: customer refunds use `request_refund` and T8; staff `issue_refund` approval stays untouched.
- `chat_once` must not leak sources/tickets from earlier messages; use the fresh per-call context as the evidence source.
- In-memory TicketDesk is only a Feature 5 seam; Feature 6 will add persistence and must keep the same method results for Feature 5 tests.
- A pre-agent handover ticket plus an agent-created ticket must result in one footer; merge by ticket ID and prefer the desk's latest status.
- Existing Phase 1 tests may rely on the default `create_app()` module-level app importing without a model; keep lazy construction.

## 8. Checkpoint (before coding)
- [ ] Spec reviewed and complete
- [ ] Plan reviewed and complete
- [ ] Tasks written
- [ ] First feature commit created
