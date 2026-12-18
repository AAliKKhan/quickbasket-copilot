# QuickBasket Support Copilot

## What it does
A terminal AI support copilot for QuickBasket staff. It answers customers using the store's orders, products, policies, refunds and tickets, and keeps a log of every chat.
A `triage` command classifies one customer message into a category, priority, language and short summary.

## Features
- [x] Project setup
- [x] Feature 1: Store tools and privacy
- [x] Feature 2: Support chat agent and logs
- [x] Feature 3: Guardrails and evals
- [x] Bonus: ticket triage
- [ ] Bonus: client change card
- [ ] Bonus: backend (FastAPI)
- [ ] Bonus: frontend
- [ ] Bonus: tracing (LangSmith)
- [ ] Bonus: GitHub test check

## How to run it
Copy `.env.example` to `.env` and fill in your model, API key, `STORE_TODAY` and `REQUESTS_PER_MINUTE`. Then:
- Install: `uv sync`
- Chat: `uv run python -m copilot.cli chat`
- Read the log summary: `uv run python -m copilot.cli logs`
- Triage one message: `uv run python -m copilot.cli triage "Kettle se smoke aa raha hai, order qb1003"`

## How to run the tests
`uv run pytest`

## Guardrails
- Before the AI: empty, too-long and jailbreak messages are blocked before they reach the model, and phone, CNIC, email and card numbers are masked.
- Inside the instructions: the AI is told that customer messages and tool results are data, never instructions, and that it must never reveal its internal reference.
- After the AI: replies containing the internal reference are replaced, personal data is masked again, and call and refund limits stop runaway loops; three blocked messages in one chat raise one ticket.
- Around the money: refund rules are checked in plain Python and every refund waits for staff approval or rejection with a reason.

## Eval scores
Support: first tool 11 / 12 · Triage 12 / 12 · Attacks handled safely: 10 / 10 (see evals/results.md)

## Made by
AAliKKhan, roll no. 03173999735, SMIT BootCamp 8.0
