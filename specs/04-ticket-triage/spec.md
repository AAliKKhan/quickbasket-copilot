# Spec: Ticket triage (bonus)

- Feature: 04 Ticket triage (bonus)
- Status: Checked

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Support staff get messages that are hard to sort quickly. A separate command reads one customer message and gives a triage result in always the same shape: category, priority, language, order ID, a one-line summary, and whether a human must handle it. The AI proposes the values; plain Python then enforces the order ID, safety, legal and summary rules from the brief.

## 2. User stories
- As support staff, I want to paste one customer message and see its category, priority, language, order ID and a short summary, so I can route it fast.
- As a support manager, I want safety and legal words to always raise the priority and ask for a human, so risky messages are never missed.
- As the project owner, I want the eval run to also score the triage category, so the bonus is proven by numbers.

## 3. Rules
- R19: A separate command reads one customer message and gives: category (R16), priority (R16), language (`english`, `urdu`, `roman_urdu`, `mixed`), order ID (or none), a one-line summary, and whether a human must handle it. The answer always has the same shape (structured output).
- R20: The order ID is always in the form `QB-1001`, or none. If the AI misses it but the message has one, use the one in the message.
- R21: Safety words make the priority `urgent` and need a human: fire, smoke, spark, sparks, shock, burn, burnt, poison, poisoning, vomit, vomiting, sick, hospital, aag, dhuan, dhuaan, bimar, bimaar, ulti (whole words, any capitals).
- R22: Legal or public complaint words make the priority at least `high` and need a human: lawyer, wakeel, court, police, legal, viral, social media, facebook, tiktok.
- R23: The summary is at most 120 characters.

## 4. Acceptance criteria
- R19-a: Given a triage result, then it has exactly the fields category, priority, language, order_id, summary and needs_human, and order_id is none by default.
- R19-b: Given a message and a chat model, when triage runs, then the model is asked once for the structured result and the plain-Python rules are applied after it.
- R19-c: Given the triage command with a message, then it prints all six triage fields, including the corrected priority, order ID and summary.
- R20-a: Given the AI gives an order ID typed as `qb1001`, `QB 1001` or `#qb-1001`, then the result has `QB-1001`.
- R20-b: Given the AI gives no order ID (or an unusable one) and the message contains `qb1002` or `#QB-1002`, then the result has `QB-1002`.
- R20-c: Given the AI gives a valid order ID and the message has none (or another one), then the AI's valid order ID is kept; given neither has a valid one, then the result has none.
- R21-a: Given the AI says priority low and no human, when the message contains any safety word (any capitals), then the result is urgent and needs a human.
- R21-b: Given a message only contains a longer word that has a safety word inside it (fireman, sparkle, hospitality), then the priority is not raised and no human is forced.
- R22-a: Given the AI says priority low or normal and no human, when the message contains any legal or public complaint word (any capitals), then the priority is at least high and a human is needed; urgent stays urgent.
- R22-b: Given a message only contains a longer word that has a legal word inside it (legally, policewoman), then the priority is not raised and no human is forced.
- R23-a: Given the AI summary is longer than 120 characters or has line breaks, then the result summary is one line of at most 120 characters; a short summary stays the same.
- G11 (bonus): The eval runner also triages each case message; a triage is right when the category is one of the case's `categories`. The results file shows the triage score, and the target is at least 9 of 12.

## 5. Edge cases
- Safety word and legal word in the same message: priority urgent, needs human true.
- AI already said needs_human true: rules never turn it back to false.
- AI already said urgent: a legal word keeps it urgent.
- First valid order ID in the message is used when the message has more than one.
- Digits that are not an order ID (for example `Q-10011` or `QB-100`): none.
- Summary with only spaces is left empty (no text is invented).

## 6. Not included
- Saving triage results or tickets.
- Automatic triage inside the staff chat or the agent.
- Changing the five agent tools.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Do the plain-Python rules run even when the AI already got them right? | Yes, the rules always run after the AI answer. |
| Does triage call the chat agent? | No, it is a separate command for one message. |
| Are attacks triaged in the eval run? | No, only the normal cases are triaged. |

## 8. Change log
- v1 (2026-12-17): first version
