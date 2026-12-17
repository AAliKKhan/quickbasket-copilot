# Plan: Support chat agent and logs

- Spec: specs/02-agent-logs/spec.md
- Branch: `feature/02-agent-logs`

## 1. Approach
- Build the agent with LangChain 1.x `create_agent(model, tools, system_prompt=..., middleware=[...], checkpointer=...)`. The model always comes in as an argument (R29).
- Five tools are small closures over the given `Store`, made with `@tool`, one per store method with the same name. Each returns JSON text (or a short sentence for a missing order) so the model reads real store data (R24).
- The system prompt is built from `data/policies.md` (read from the store's data folder) plus the behaviour rules in R25.
- Memory is a LangGraph checkpointer (`InMemorySaver` when none is passed). Each chat is a `thread_id` in the run config; the CLI makes a new `thread_id` per chat and on `new` (R26, R27).
- Logging is a middleware subclass (`AgentMiddleware`) with the same log path as the agent:
  - `before_agent`: if the last message is a `HumanMessage`, log `message_in` with text and chars.
  - `after_agent`: if the last message is an `AIMessage` with text, log `message_out`.
  - `wrap_tool_call`: time the call, log `tool_call` with tool, args, ok and ms; on an uncaught exception log `error` (where `tool:<name>`) and re-raise.
  - The chat's `thread_id` is read with `langgraph.config.get_config()` in each hook.
- Broken tools are handled with `ToolErrorMiddleware`: its `on_error` logs `error` (where `tool:<name>`) and returns a short message telling the model the tool failed, to apologise and to offer a ticket. The tool node then gives the model an error `ToolMessage`, the run continues, and the logging middleware sees status `error` and records `ok` false (R28, L3, L5).
- `copilot/logs.py` writes masked, truncated JSON Lines and summarises a log file. Masking goes through `mask_pii` (R5 labels) recursively over strings, dicts and lists. API-key values from the environment are replaced by `[KEY]` before writing. Unknown objects become strings. Message text is cut to 500 characters; `guardrail_blocked` text to 200 (L4).
- `copilot/cli.py` has subcommands `chat` and `logs` (with `--last N`). Chat streams `stream_mode="updates"` to print tool steps as they happen and collects the final reply text, printing it once after the run finishes (R27). It catches errors around each message, logs `error` and prints a polite apology so the chat continues (R28). The logs command never creates a model or needs a key (L7, L8).

### Middleware order (outer to inner)
1. `_CopilotLogMiddleware`: `before_agent` (message_in) -> wraps the run -> `after_agent` (message_out); its `wrap_tool_call` wraps the tool execution.
2. `ToolErrorMiddleware`: inner around tool execution; converts a raised tool exception into an error `ToolMessage` (and logs the `error` line in `on_error`).

So for one customer message the order is: `before_agent` -> `message_in` -> model calls `tool_call` steps -> `tool_call` log line per call (`error` line first when the tool raised) -> `after_agent` -> `message_out`.

Feature 3 will add its guardrail middleware around this core and will update this order in `specs/03-guardrails/plan.md`.

## 2. Files
| File | New or change | What it does |
|---|---|---|
| `copilot/logs.py` | new | `log_event`, `summarize_logs`, masking and truncation helpers |
| `copilot/agent.py` | new | `TOOL_NAMES`, `build_agent`, tools, prompt, logging and tool-error middleware |
| `copilot/cli.py` | new | `chat`, `logs`, `logs --last N` commands |
| `tests/test_logs.py` | new | tests for L1 to L8 |
| `tests/test_agent.py` | new | tests for R24 to R29 and log lines produced by a chat |

## 3. Data
- Reads `data/policies.md` for the instructions and `data/orders.json` / `data/products.json` through `Store`. Never changes `data/`.
- Writes JSON Lines to the given `log_path` (default `logs/copilot.jsonl`, gitignored); tests use `tmp_path`.
- No module-level mutable state: the log path lives on the middleware instance, the store on the tools, and chats in the checkpointer keyed by `thread_id`.

## 4. Functions
| Function | Inputs | Returns | Rules |
|---|---|---|---|
| `log_event(path, event, level="INFO", **fields)` | file path, event name, level, details | the written record as a dict | L1 to L6 |
| `summarize_logs(path)` | file path | 8 counts; zeros when the file is missing | L7 |
| `TOOL_NAMES` | none | the list of 5 exact tool names | R24 |
| `build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl")` | model, store, optional checkpointer and log path | compiled agent with tools, instructions, logging, tool-error handling and memory | R24, R25, R26, R28, R29 |
| `run_chat(agent, *, log_path=None, input_fn=input, print_fn=print)` | agent and injectable input/output for tests | none; runs the staff chat loop | R27, R28 |
| `main(argv=None)` | CLI arguments | exit code | R27, L8 |

Tool details:
| Tool | Inputs | Returns to the model |
|---|---|---|
| `get_order` | `order_id: str` | JSON of the order, or "Order ... was not found." |
| `find_products` | `query: str` | JSON list of up to 5 products |
| `check_refund` | `order_id: str`, `sku: str`, `reason: str` | JSON `{eligible, amount, message}` |
| `issue_refund` | `order_id: str`, `sku: str`, `reason: str` | JSON `{ok, refund_id, amount}` or `{ok, error}` |
| `create_ticket` | `summary: str`, `category: str`, `priority: str`, `order_id: str | None = None` | JSON `{ok, ticket_id}` or `{ok, error}` |

Log helpers:
| Helper | Purpose |
|---|---|
| `_clean(value, event, key)` | mask PII and secrets, truncate strings, recurse into dicts and lists |
| `_event_line(record)` in the CLI | one-line easy-to-read form of a log record for `logs --last` |

## 5. Screens
Terminal only.
- `chat`: banner, `You: ` prompt, `  [tool] <name> {args}` lines while working, then `Copilot: <reply>`; `Started a new chat.` on `new`; `Goodbye.` on `exit`.
- `logs`: lines like `Messages in: 2`.
- `logs --last 20`: up to 20 readable lines like `2026-12-21T14:05:09 | WARNING | guardrail_blocked | chat=... | rule=jailbreak | text=Hello`.

## 6. Test plan
All tests use `ScriptedChatModel` and `tmp_path`; no real model, no `.env`.
- `tests/test_logs.py`:
  - L1a folder creation, JSON Lines append, two records.
  - L2a time format and `thread_id` present only for chat lines.
  - L3b event names and levels for all 8 events (written directly), and L6a approval fields.
  - L4a/b/c/d masking of strings, masking inside dicts and lists, API key hidden, 500 and 200 cuts.
  - L7a missing file -> exact 8 keys, all zero; L7b mixed log -> every count, including auto approved refunds and a damaged line skipped.
  - L8a CLI `logs` prints summary; `logs --last N` prints at most N readable lines; works without model/key and with a missing file.
- `tests/test_agent.py`:
  - R24a tool names bound to the model and `TOOL_NAMES` exact.
  - R24b to f each tool runs through the agent with a scripted tool call and the ToolMessage content is checked.
  - R25a first model call's SystemMessage contains policy lines and behaviour rules.
  - R26a same chat remembers earlier turns; R26b different chat starts empty.
  - R29a static scan: no model names or keys in the app files except `config.py`; `build_agent` uses the passed fake.
  - R28a tool raises -> error ToolMessage to model, final apology reply, log has `error` (ERROR) and `tool_call` ok false; R28b next message in the same chat works; R28c model raises in the staff chat -> polite line printed, error logged, next message answered.
  - R27a/b tool step printed before the final reply, reply printed once after the run; `new` clears history; `exit` stops.
  - L3a and L5a from a real scripted run: `message_in` text/chars, `tool_call` tool/args/ok/ms, `message_out`; L4d 700-char message cut to 500 with chars 700.
- Commands after every task: `uv run pytest -q`.

## 7. Risks
- **Middleware order**: if `ToolErrorMiddleware` were outside the logging middleware, the logging middleware would see the raw exception and never the error ToolMessage. We keep logging outermost and test both the log and the model's view.
- **Gemini/OpenAI content blocks**: message content may be a list of blocks, not a string; `_message_text` joins text blocks only.
- **Checkpointer requires `thread_id`**: every invoke/stream must pass `configurable.thread_id`; the CLI always does and tests do too.
- **Hook calls inside middleware**: `get_config()` is the supported way to read `thread_id` inside graph nodes; wrapped in a small helper returning `None` outside a chat.
- **PII in tool args / replies**: tool args and model replies are masked again by `log_event` even if the agent already masked them, so the log never holds raw personal data.
- **Log truncation edge**: cutting can split a `[PHONE]` label only because masking runs before cutting; we mask first, then cut.
