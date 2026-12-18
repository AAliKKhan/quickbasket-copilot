# Spec: Tracing (bonus)

- Feature: 08 Tracing (bonus)
- Status: In Progress

## Why

Bonus 5 asks for LangSmith tracing so staff can inspect what the copilot did.
This spec needs two real traces:

1. one blocked attack
2. one refund chat with a staff decision

## User story

As a developer, I want each chat run traced to LangSmith so I can inspect tool calls,
messages, and human approval decisions.

## Rules

- Tracing must be opt-in through `.env` / environment variables.
- No LangSmith key may be committed.
- Existing tests must stay green without a LangSmith key.
- The blocked-attack trace must show the unsafe request being blocked.
- The refund trace must show the refund request, pending approval, and the staff approve/reject step.

## Acceptance criteria

- [ ] `.env.example` and README explain how to enable LangSmith tracing.
- [ ] With `LANGSMITH_TRACING=true` and a valid `LANGSMITH_API_KEY`, a normal chat run appears in LangSmith.
- [ ] A blocked attack trace is captured as a screenshot/artifact for the answer sheet.
- [ ] A refund-with-staff-decision trace is captured as a screenshot/artifact for the answer sheet.

## Out of scope

- Automatic screenshot capture.
- Committing `.env` or trace secrets.
