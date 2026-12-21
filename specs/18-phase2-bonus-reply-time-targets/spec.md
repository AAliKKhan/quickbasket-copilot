# Spec: Reply-time targets bonus (Phase 2)

- Feature: 18 Phase 2 bonus: Reply-time targets
- Status: Draft

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Staff need to see how long they have to answer each customer ticket and which tickets are already past that time. Targets depend only on ticket priority: urgent 1 hour, high 4 hours, normal 24 hours and low 48 hours. Overdue tickets must come first in the open-ticket working list so staff see the most at-risk work first without changing the existing priority and age ordering for on-time tickets.

## 2. User stories
- As a support agent, I want a reply-time target for each priority, so that I know when a ticket should be answered.
- As a support agent, I want to see the reply deadline and whether a ticket is overdue, so that I can judge urgency at a glance.
- As a support lead, I want overdue tickets shown before on-time tickets, so that late work is not hidden behind newer or higher-priority work.
- As a customer, I want my ticket list and chat contract to stay unchanged, so that internal staff timing information does not alter what I see.
- As a developer, I want the existing ticket data and CLI behavior to keep working, so that this bonus adds timing guidance without breaking earlier features.

## 3. Rules
- RT1: The reply-time target is urgent 1 hour, high 4 hours, normal 24 hours and low 48 hours from the ticket's creation time.
- RT2: A ticket is overdue when it is still open or in progress, has no staff reply, and the current time is at or after its reply-time target.
- RT3: A ticket that has a staff reply is not overdue; tickets waiting on the customer, resolved or closed are not overdue.
- RT4: Overdue open tickets are listed before on-time open tickets; within each group the existing urgent-first then oldest-first order is kept.
- RT5: Staff CLI ticket listings show the numeric target and deadline for every ticket, and clearly mark overdue tickets; the single-ticket staff view also shows the timing details.
- RT6: The existing customer chat, customer ticket fields, staff web/JSON routes, ticket fields, validation, status moves, triage and refund behavior stay unchanged.
- RT7: All Phase 1 and earlier Phase 2 tests keep passing unchanged.

## 4. Acceptance criteria
- RT1-a: Given each priority urgent, high, normal and low, when its reply target is requested, then the target is 1, 4, 24 and 48 hours respectively.
- RT1-b: Given a ticket created at a known time, when its deadline is calculated, then it is creation time plus the priority's target hours.
- RT2-a: Given an open ticket with no staff reply, when the current time is just before its deadline, then it is not overdue; when the time is exactly at or after the deadline, then it is overdue.
- RT2-b: Given an in-progress ticket with no staff reply past its deadline, then it is overdue; given one with a staff reply, then it is not overdue.
- RT3-a: Given tickets with statuses waiting on customer, resolved or closed, when tested past their deadlines, then none is overdue.
- RT4-a: Given a mix of overdue and on-time open tickets with different priorities and ages, when the open list is viewed, then every overdue ticket appears before every on-time ticket, and each group keeps urgent first then oldest first.
- RT4-b: Given all open tickets are on time, when the open list is viewed, then the existing urgent-first then oldest-first order is unchanged.
- RT5-a: Given a staff tickets listing with on-time and overdue tickets, then each line shows target hours, deadline and overdue state, with overdue tickets first.
- RT5-b: Given a staff ticket detail view, then it includes the reply target, deadline and overdue state in addition to the existing fields.
- RT6-a: Given the full suite and existing staff/customer API tests, when they run, then responses and ticket field sets are unchanged.
- RT7-a: Given the full suite, when tests run offline, then every existing test still passes.

## 5. Edge cases
- At the exact deadline, the ticket is already overdue.
- A ticket replied to before the deadline is not overdue; a late reply also stops it being overdue because the reply target has been met.
- Waiting-on-customer tickets are not overdue even if staff did not record a reply text, because the next action belongs to the customer.
- Tickets without a parseable creation time or with an unknown priority do not crash listing; they remain ordered by the existing rules and are not marked overdue.
- Closing or resolving a ticket removes it from the open list, so it cannot appear overdue there.
- Time comparisons must handle stored timestamps with or without timezone offsets without raising errors.

## 6. Not included
- Customer-visible reply deadlines or overdue labels.
- Reminder notifications, automatic escalation, auto-closing or timers.
- Changing priority rules, triage priorities, ticket reasons or status moves.
- Adding new persisted ticket fields or changing existing ticket JSON shapes.
- Changing staff web routes, frontend pages or adding a new staff ticket API.
- New dependencies or live model calls in tests.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Which bonus should be built next? | Priority reply-time targets with overdue tickets shown first. |
| Which base should the bonus branch use? | Start from the current unmerged streaming bonus branch; merging remains the user's decision. |

## 8. Change log
- v1 (2026-12-21): first version for the Phase 2 reply-time targets bonus based on the client brief and the user's selected bonus.
