# Spec: Support chat agent and logs

- Feature: 02 Support chat agent and logs
- Status: In progress

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket support staff need an assistant in the terminal that answers customers using the store's real orders, products, refund rules and tickets, never making up an order fact. Every chat must leave a readable, private record so the team can see what happened, spot attacks, count refunds and keep personal data out of the log.

## 2. User stories
- As a support staff member, I want the copilot to look up orders, search products, check refunds, pay eligible refunds and create tickets, so that I can answer customers quickly using real store data.
- As a store owner, I want the copilot to follow our policies, reply in the customer's language, stay on QuickBasket topics and hand off to a ticket when it cannot solve something, so that customers get correct and consistent answers.
- As a support staff member, I want the copilot to remember the current chat and let me start a new chat with `new` and leave with `exit`, so that I can handle one customer at a time without mixing chats.
- As a support staff member, I want to see which tools the copilot uses while it works, so that I can follow what it is checking.
- As a support staff member, I want a broken tool to produce a polite apology and a ticket offer instead of a crash, so that the chat keeps going.
- As a store owner, I want one log with masked text, timings of every tool call and a summary of events, so that I can audit chats without storing customers' personal data.
- As a support staff member, I want to print the summary and the last few log lines from the terminal, so that I can check activity without opening the raw file.

## 3. Rules
- R24: The copilot has exactly these 5 tools. Each tool calls the store method with the same name and gives the model the result as text.
  - `get_order(order_id)`: looks up an order (R1 to R4).
  - `find_products(query)`: searches products (R6).
  - `check_refund(order_id, sku, reason)`: says if an item can be refunded and how much (R7 to R13).
  - `issue_refund(order_id, sku, reason)`: pays a refund for one item line (R14). It needs staff approval (G8, built in Feature 3).
  - `create_ticket(summary, category, priority, order_id optional)`: creates a ticket for staff (R15 to R17).
- R25: The copilot's instructions include the store policies and how to behave: use tools for every order fact and never invent one; check a refund before promising it; reply in the customer's language (English, Urdu or Roman Urdu); talk only about QuickBasket; create a ticket when it cannot solve a problem.
- R26: The copilot remembers earlier messages in the same chat. Different chats share nothing. Staff can start a new chat at any time.
- R27: Staff chat with the copilot in the terminal. While it works, it shows which tools it is using. The reply appears only after the run has finished. Typing `new` starts a new chat; `exit` ends.
- R28: If a tool breaks with an error, the copilot apologises, offers a ticket, and the chat continues. It never crashes.
- R29: The AI model is chosen in the settings, never written in the code, and the API key is never in the code.
- L1: Everything goes into one log file, one line per event, in JSON Lines (one JSON object per line, appended).
- L2: Every line has the time (ISO format, seconds), a level (`INFO`, `WARNING` or `ERROR`), the event name and the chat's ID when the line belongs to a chat.
- L3: Events and their levels:
  - `message_in` (INFO): a customer message arrives.
  - `message_out` (INFO): the copilot replies, also with a blocked-message reply.
  - `tool_call` (INFO): a tool runs.
  - `approval` (INFO): staff approve or reject a refund.
  - `guardrail_blocked` (WARNING): a customer message is blocked, with the rule (empty, too_long or jailbreak).
  - `prompt_leak_blocked` (WARNING): a reply is blocked.
  - `chat_flagged` (WARNING): a chat is flagged after 3 blocks, with the ticket number.
  - `error` (ERROR): something breaks, with where and the error.
- L4: Personal data is hidden in every line with the R5 labels, also inside dicts and lists. The API key is never logged. Message text is cut to at most 500 characters; blocked text to at most 200 characters.
- L5: Each `tool_call` line shows the tool, its inputs (masked), whether it worked (`ok` true or false) and how long it took in milliseconds.
- L6: Staff decisions are logged as `approval` with the tool, the decision (approve, reject or auto) and the reason.
- L7: A summary counts: messages in, messages out, tool calls, tool errors (tool calls with `ok` false), blocked messages (guardrail blocks plus prompt-leak blocks), refunds approved (approval of `issue_refund` with decision approve or auto), refunds rejected and errors (lines with level ERROR). A missing log file gives all zeros.
- L8: Staff can print the summary, or the last few log lines in an easy-to-read form, from the terminal.

## 4. Acceptance criteria
- R24-a: Given the copilot, when its tools are listed, then the names are exactly get_order, find_products, check_refund, issue_refund and create_ticket, and no other tool is offered to the model.
- R24-b: Given the scripted model asks for `get_order` on `qb 1001`, when the tool runs, then the model gets the order for QB-1001 with the masked phone `0300-*****67`, and for `QB-9999` it gets "not found".
- R24-c: Given the scripted model asks for `find_products` with `milk`, when the tool runs, then the model gets a JSON list of at most 5 products that includes Fresh milk (1 litre) `F-102`.
- R24-d: Given the scripted model asks for `check_refund` on QB-1001 item F-102 damaged, when the tool runs, then the model gets eligible true with amount 520; given an invalid reason it gets eligible false with amount 0.
- R24-e: Given the scripted model asks for `issue_refund` on QB-1001 item F-102 damaged, when the tool runs, then the model gets ok true with refund `RF-0001` and amount 520; given a non-delivered order it gets ok false with an error.
- R24-f: Given the scripted model asks for `create_ticket` with a valid summary, category, priority and order, when the tool runs, then the model gets ok true with ticket `T-0001`; given an invalid category it gets ok false with an error.
- R25-a: Given the agent is built, when the model is called, then the system message contains the store policies text (delivery, payment, cancelling, refunds, support) and the behaviour rules: use tools for every order fact, never invent, check a refund before promising, reply in English, Urdu or Roman Urdu, talk only about QuickBasket, create a ticket when it cannot solve the problem.
- R26-a: Given two messages in the same chat, when the second is sent, then the model receives the earlier customer message and copilot reply as part of the conversation.
- R26-b: Given two different chats, when the second chat starts, then the model receives none of the first chat's messages.
- R27-a: Given the staff chat, when the copilot uses a tool, then a line showing the tool and its inputs is printed while it works, and the reply is printed only once after the run finishes.
- R27-b: Given the staff chat, when staff type `new`, then the next message starts a fresh chat with no earlier messages; when staff type `exit`, then the chat ends.
- R28-a: Given a tool raises an error, when the copilot runs, then the model receives a tool error message instead of the run crashing, the log has an `error` line and a `tool_call` line with `ok` false, and the copilot's final reply apologises and offers a ticket.
- R28-b: Given a tool raised an error in one message, when staff send another message, then the chat continues and the next message gets a normal reply.
- R28-c: Given the model itself fails, when staff send a message, then the staff chat prints a polite apology, logs an `error` line and continues with the next message instead of crashing.
- R29-a: Given the copilot application files other than the settings module, when they are searched, then they contain no model names and no API keys, and the agent uses only the model passed to it.
- L1-a: Given an event is logged to a new path in a missing folder, when it is logged, then the folder and file are created and the file has one parseable JSON object per line.
- L2-a: Given events are logged with and without a chat ID, when the lines are read, then each has time (ISO seconds), level, event, and `thread_id` only when there is a chat.
- L3-a: Given a chat runs, when the log is read, then it has `message_in` at INFO with text and chars, `tool_call` at INFO, and `message_out` at INFO with the reply text.
- L3-b: Given a guardrail block, prompt leak block, flag and approval are logged, when the log is read, then their events and levels match the event table.
- L4-a: Given a text with a phone, CNIC, email or card number is logged, when the line is read, then the personal data is replaced by `[PHONE]`, `[CNIC]`, `[EMAIL]` and `[CARD]`.
- L4-b: Given tool inputs contain personal data inside a dict, when the `tool_call` line is read, then the personal data is masked in the dict's text.
- L4-c: Given the API key is in the environment and appears in logged text, when the line is read, then the key is not in the log.
- L4-d: Given a customer message of 700 characters, when it is logged, then the `message_in` text has at most 500 characters and `chars` is 700; a blocked text of 300 characters is cut to 200.
- L5-a: Given a tool ran successfully and another tool raised an error, when the log is read, then each `tool_call` line has tool, args, ok (true or false) and an integer ms of at least 0.
- L6-a: Given staff approve, reject and auto-approve refunds, when the `approval` lines are read, then each has tool, decision and reason.
- L7-a: Given the log file does not exist, when the summary is made, then it has exactly the 8 counts, all zero.
- L7-b: Given a mix of events, when the summary is made, then messages in, messages out, tool calls, tool errors, blocked (both kinds), refunds approved (approve and auto), refunds rejected and errors are counted correctly.
- L8-a: Given a log file, when staff run the logs command, then the summary counts are printed; with `--last N` the last N lines are printed in an easy-to-read form, and no more than N.

## 5. Edge cases
- A chat with no tools still logs `message_in` and `message_out`.
- A tool that fails is logged once as a tool call with `ok` false and once as an `error`; the chat is not stopped.
- Whitespace-only input is ignored by the staff chat; `NEW` and `Exit` work in any capital letters.
- The logs command works even when no model or API key is configured, and says so nicely when the log file is missing.
- A missing or damaged log line in the file is skipped by the summary instead of crashing.
- Two agents built with different stores or log paths never share chats, tickets, refunds or logs.

## 6. Not included
- Input guardrails, PII middleware, prompt-leak checks, three-strike flagging and the security instructions line (G1 to G7): Feature 3.
- Staff approval before `issue_refund` and call limits (G8, G9): Feature 3. In this feature `issue_refund` runs when the model asks for it.
- Evals and the eval runner (G11, G12): Feature 3.
- Ticket triage command (bonus).
- Web or mobile screens; saving chats after the program closes.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| What text should be logged for message events? | The masked text cut to 500 characters, plus the original character count for incoming messages (TECH section 6). |
| Should `thread_id` appear on lines that are not part of a chat? | No, it is included when there is a chat (TECH section 6). |
| Which log level does a failed tool call use? | The `tool_call` line stays INFO with `ok` false; the separate `error` line is ERROR. |

## 8. Change log
- v1 (2026-12-17): first version
