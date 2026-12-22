# Plan: Phase 2 Durable Customer Sessions and Conversation History

- Spec: `specs/21-phase2-durable-sessions-and-history/spec.md`

## 1. Approach

Use one shared state layer for customer authentication, rate limits, and saved conversations. When `DATABASE_URL` is configured in production, that layer uses a small Postgres connection pool and a durable LangGraph checkpointer so every app instance sees the same state and agent context. Local development and offline tests keep an in-memory implementation with the same interface. The customer web app fetches the latest conversation after login and renders it with the existing safe DOM helpers.

## 2. Files

| File | New or changed | What it does |
|---|---|---|
| `specs/21-phase2-durable-sessions-and-history/spec.md` | Changed | Marks the feature done after verification. |
| `specs/21-phase2-durable-sessions-and-history/plan.md` | New | Describes this implementation. |
| `specs/21-phase2-durable-sessions-and-history/tasks.md` | New | Tracks the small implementation steps. |
| `pyproject.toml` | Changed | Adds `psycopg[binary,pool]` and `langgraph-checkpoint-postgres`. |
| `uv.lock` | Changed | Locks the new packages. |
| `copilot/customer_state.py` | New | Shared state protocol, in-memory store, Postgres store, schema, token hashing, and checkpointer builder. |
| `copilot/api.py` | Changed | Uses the shared customer state, persists exchanges, passes the durable checkpointer to the customer agent, and adds `GET /api/conversations/latest`. |
| `frontend/app.js` | Changed | Restores the latest conversation after customer login without browser storage. |
| `tests/test_customer_persistence.py` | New | Offline multi-instance, history, persistence, frontend restore, and expiry tests, plus an optional Postgres integration test. |
| `tests/test_customer_api.py` | Changed only if needed | Keeps the health-only app construction offline when `DATABASE_URL` exists in `.env`. |

## 3. Data

Postgres tables created idempotently by the customer state store:

```sql
CREATE TABLE customer_sessions (
    token_hash TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    expires_at DOUBLE PRECISION NOT NULL
);

CREATE TABLE customer_login_failures (
    id BIGSERIAL PRIMARY KEY,
    customer_id TEXT NOT NULL,
    occurred_at DOUBLE PRECISION NOT NULL
);

CREATE TABLE customer_message_events (
    id BIGSERIAL PRIMARY KEY,
    customer_id TEXT NOT NULL,
    occurred_at DOUBLE PRECISION NOT NULL
);

CREATE TABLE customer_conversations (
    customer_id TEXT NOT NULL,
    chat_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (customer_id, chat_id)
);

CREATE TABLE customer_messages (
    id BIGSERIAL PRIMARY KEY,
    customer_id TEXT NOT NULL,
    chat_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    text TEXT NOT NULL,
    sources JSONB NOT NULL DEFAULT '[]'::jsonb,
    ticket JSONB,
    created_at TEXT NOT NULL,
    FOREIGN KEY (customer_id, chat_id)
        REFERENCES customer_conversations (customer_id, chat_id)
        ON DELETE CASCADE
);
```

Example saved message:

```json
{
  "role": "assistant",
  "text": "Refunds are paid within 7 days. Our team replies within 24 hours.",
  "sources": [
    {"text": "Refunds are paid within 7 days.", "source": "Refund policy", "file": "07-refund-policy.md", "score": 0.91}
  ],
  "ticket": {"ticket_id": "T-0001", "status": "open"},
  "created_at": "2026-12-22T10:15:30+00:00"
}
```

In-memory state uses the same message shape and a per-customer conversation map. Session tokens are stored as SHA-256 hashes in both implementations.

## 4. Functions

| Function | Input | Output | Rules |
|---|---|---|---|
| `configured_database_url()` | environment | normalized Postgres URL or `None` | DS3 |
| `hash_session_token(token)` | bearer token string | SHA-256 hex digest | DS4 |
| `InMemoryCustomerStateStore.issue_session(customer_id, ttl_seconds)` | customer ID | raw bearer token | DS1, DS4 |
| `issue_session` | customer ID | raw bearer token | DS1, DS4 |
| `customer_for(token)` | raw bearer token | customer ID or `None` | DS1, DS4 |
| `revoke(token)` | raw bearer token | none | DS2 |
| `login_locked(customer_id)` | customer ID | boolean | DS2 |
| `record_failure(customer_id)` | customer ID | none | DS2 |
| `clear_failures(customer_id)` | customer ID | none | DS2 |
| `allow_message(customer_id)` | customer ID | boolean | DS2 |
| `append_exchange(customer_id, chat_id, user_text, reply, sources, ticket)` | exchange data | none | DS5, DS6 |
| `latest_conversation(customer_id)` | customer ID | `{"chat_id": str \| None, "messages": list}` | DS6, DS7 |
| `PostgresCustomerStateStore.checkpointer()` | none | initialized `PostgresSaver` | DS3, DS10 |
| `_Backend.customer_state()` | none | configured customer state store | DS3 |
| `_Backend.checkpointer()` | none | durable or in-memory checkpointer | DS3, DS10 |
| `_execute_customer_chat(...)` | backend, customer, chat, message | reply payload | DS5 |
| `GET /api/conversations/latest` | bearer token | latest chat and messages | DS6, DS7 |
| `restoreLatestConversation()` in `app.js` | none | sets saved chat and renders messages, or starts a new chat | DS8, DS9 |

## 5. Screens

After the customer submits valid credentials, the login screen changes to the chat screen only after the latest conversation request finishes:

- Saved history exists: the old user and assistant messages appear in order with their sources and ticket badges, and the chat ID matches the saved conversation ID.
- No saved history exists: the normal greeting appears and a new chat ID is created.
- Starting a new chat clears the visible messages and generates a new ID without deleting saved server history.
- Logging out clears the visible session; logging in again restores the latest saved conversation.

All saved text is rendered with `textContent` through the existing `appendMessage`, `appendSources`, and `appendTicket` helpers. No browser storage or unsafe HTML is introduced.

## 6. Test plan

| Test name | Checks criterion | Test file |
|---|---|---|
| `test_shared_sessions_survive_instance_change` | DS1-a, DS10-a | `tests/test_customer_persistence.py` |
| `test_logout_revokes_token_across_instances` | DS2-a | `tests/test_customer_persistence.py` |
| `test_login_lock_and_message_limit_are_shared` | DS2-b, DS2-c | `tests/test_customer_persistence.py` |
| `test_session_tokens_are_hashed_and_expire` | DS4-a | `tests/test_customer_persistence.py` |
| `test_normal_and_streaming_chats_save_exchange` | DS5-a | `tests/test_customer_persistence.py` |
| `test_latest_history_is_ordered_and_customer_scoped` | DS6-a, DS6-b, DS7-a | `tests/test_customer_persistence.py` |
| `test_latest_history_is_empty_for_new_customer` | DS7-a | `tests/test_customer_persistence.py` |
| `test_history_write_failure_does_not_break_chat` | DS5-a, DS3 edge case | `tests/test_customer_persistence.py` |
| `test_frontend_restores_latest_history_safely` | DS8-a, DS8-b, DS9-a | `tests/test_customer_persistence.py` |
| `test_database_url_and_in_memory_fallback` | DS3-a | `tests/test_customer_persistence.py` |
| `test_postgres_state_store_round_trip` (skipped without `TEST_DATABASE_URL`) | DS3-a, DS4-a, DS5-a, DS6-a, DS10-a | `tests/test_customer_persistence.py` |

The full suite is run with `LANGSMITH_TRACING=false uv run pytest -q`.

## 7. Risks

- PostgreSQL connection limits: use a pooled connection string and a small per-instance pool, and close owned pools on app shutdown.
- Database outage or missing configuration: session operations return a safe error rather than exposing connection details; history-write failures are logged and do not discard the assistant reply.
- Test pollution when `.env` has a real database: app construction only enables the environment database for the production-style no-argument app; tests inject their in-memory store. The optional Postgres test only runs when `TEST_DATABASE_URL` is explicitly set.
- Token leakage: only hashes are stored; logs and API responses never include bearer tokens or `DATABASE_URL`.
- Stale schema or concurrent cold starts: all table creation and checkpointer setup statements are idempotent.
