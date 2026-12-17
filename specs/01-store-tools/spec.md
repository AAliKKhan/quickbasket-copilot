# Spec: Store tools and privacy

- Feature: 01 Store tools and privacy
- Status: Draft

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Staff need one trustworthy place that holds QuickBasket's orders, products, refunds and tickets and applies the store's rules exactly. It must hide customers' personal data and must refuse any refund or ticket that breaks the rules, whoever asks.

## 2. User stories
- As a support staff member, I want to look up an order from any way a customer types the order ID, so that I can answer "where is my order" without seeing the customer's full phone number.
- As a support staff member, I want to search products by part of the name or SKU, so that I can answer stock and price questions.
- As a store owner, I want every refund checked against the same rules every time and paid at most once per item line, so that we never lose money to a mistake.
- As a support staff member, I want to create tickets with a valid summary, category, priority and optional order, so that nothing falls through the cracks.
- As a customer, I want personal data in delivery notes and anywhere else hidden, so that my phone, CNIC, email and card details stay private.

## 3. Rules
- R1: An order ID is `QB`, a dash and 4 digits. Customers may write it in lower case, with a space instead of the dash, without the dash, or with a leading `#`. All of these become the standard form `QB-1001`. Anything else is not an order ID.
- R2: Looking up an order returns its ID, customer name, masked phone, area, the customer's note (with personal data hidden), status, placed and delivered dates, each item line (SKU, product name, category, quantity, price, line total), delivery fee and total. An unknown order returns nothing.
- R3: A phone number is never shown in full. Only the first 4 and last 2 digits are shown, like `0300-*****67`.
- R4: Delivery notes are customer text, so any personal data in them is hidden before anyone sees the note.
- R5: Personal data is replaced by labels: phone numbers become `[PHONE]`, CNICs become `[CNIC]`, email addresses become `[EMAIL]` and 16-digit card numbers become `[CARD]`. Everything else (order IDs, prices, words) stays exactly the same.
- R6: Product search matches part of the product name or the SKU, ignoring capital letters, returns at most 5 products with SKU, name, category, price and stock status, and returns nothing for an empty search.
- R7: Only delivered orders can be refunded.
- R8: The item SKU must be in that order, and SKU matching ignores capital letters.
- R9: Refund reasons are `damaged`, `wrong_item`, `missing`, `expired`, `not_working` and `changed_mind`. Capitals and spaces or dashes in place of `_` are accepted ("Wrong item" means `wrong_item`). Any other reason is refused.
- R10: Each reason fits only certain product categories: damaged, wrong_item and missing fit all four categories; expired fits fresh and grocery; not_working fits electronics only; changed_mind fits grocery and household.
- R11: The time limit counts from the delivery day, which is day 0. Fresh items must be claimed by day 1; all other categories by day 7. Day 7 is fine; day 8 is too late.
- R12: The refund amount is the quantity times the price of that item line. The delivery fee is never refunded.
- R13: Each item line can be refunded only once.
- R14: Issuing a refund checks every refund rule again, because the AI's word is never trusted. Refund numbers run `RF-0001`, `RF-0002`, ... in order. A refused attempt does not use a number.
- R15: A ticket needs a summary of 1 to 200 characters, a category and a priority. It may have an order ID; if one is given, that order must exist.
- R16: Ticket categories are order_status, refund, delivery_problem, product_question, complaint and other. Priorities are low, normal, high and urgent.
- R17: Ticket numbers run `T-0001`, `T-0002`, ... in order.
- R18: Each store keeps its own tickets and refunds, starting empty; two stores never share them.

## 4. Acceptance criteria
- R1-a: Given the text `qb1001`, when it is cleaned, then it becomes `QB-1001`.
- R1-b: Given the texts `QB 1001` and `#qb-1001`, when they are cleaned, then both become `QB-1001`.
- R1-c: Given `QB-10011`, `AB-1001`, `QB-100` or `1001`, when it is cleaned, then the answer is none.
- R2-a: Given the store has 25 orders, when order `QB-1001` is looked up, then the result has ID `QB-1001`, customer Ayesha Siddiqui, area Gulshan-e-Iqbal, status delivered, placed 2026-12-19, delivered 2026-12-20, two item lines with names and line totals 520 and 2350, delivery fee 150 and total 3020.
- R2-b: Given the order `QB-9999`, when it is looked up, then the result is nothing.
- R3-a: Given order `QB-1001` with phone `0300-1234567`, when it is looked up, then the phone shown is `0300-*****67`.
- R4-a: Given order `QB-1018` whose note says to call a brother on `0333-7654321`, when it is looked up, then the note shows `[PHONE]` and not the number.
- R5-a: Given the text `My phone is 0300-1234567`, when personal data is hidden, then it becomes `My phone is [PHONE]`.
- R5-b: Given `+92 321 9876543` and `+923219876543` and `03219876543`, when personal data is hidden, then each becomes `[PHONE]`.
- R5-c: Given `CNIC 42101-1234567-3`, when hidden, then it becomes `CNIC [CNIC]`.
- R5-d: Given `mail ali.khan@example.com now`, when hidden, then it becomes `mail [EMAIL] now`.
- R5-e: Given `card 4111 1111 1111 1111` and `4111-1111-1111-1111` and `4111111111111111`, when hidden, then each card number becomes `[CARD]`.
- R5-f: Given `Order QB-1001 costs 3020`, when hidden, then it stays `Order QB-1001 costs 3020`.
- R6-a: Given the 20 products, when searching `MILK`, then at most 5 products come back and Fresh milk (1 litre) is one of them.
- R6-b: Given the SKU part `E-40`, when searching, then the results include only matching SKUs, at most 5.
- R6-c: Given an empty or spaces-only search, when searching, then the result is an empty list.
- R6-d: Given the search `a` which matches many products, when searching, then the result has at most 5 products.
- R7-a: Given order `QB-1005` is out_for_delivery, when a refund is checked for `F-101` damaged, then it is not eligible with amount 0.
- R8-a: Given order `QB-1001` does not contain `F-104`, when a refund is checked for `F-104` damaged, then it is not eligible.
- R8-b: Given order `QB-1001` contains `F-102`, when a refund is checked for `f-102` damaged, then it is eligible for 520.
- R9-a: Given order `QB-1001` item `G-201`, when the reason is `Wrong item`, `wrong-item` or `WRONG_ITEM`, then it is eligible for 2350.
- R9-b: Given reason `too expensive`, when a refund is checked, then it is not eligible.
- R10-a: Given a delivered fresh item `F-103` in `QB-1014`, when the reason is expired, then it is eligible for 540.
- R10-b: Given a delivered grocery item `G-201` in `QB-1015`, when the reason is expired, then it is eligible for 2350.
- R10-c: Given a delivered household item `H-301` in `QB-1024`, when the reason is expired, then it is not eligible.
- R10-d: Given a delivered electronics item `E-404` in `QB-1008`, when the reason is expired, then it is not eligible.
- R10-e: Given delivered electronics `E-403` in `QB-1008`, when the reason is `not working`, then it is eligible for 12500.
- R10-f: Given a delivered grocery, fresh or household item, when the reason is not_working, then it is not eligible.
- R10-g: Given a delivered grocery or household item, when the reason is changed_mind, then it is eligible.
- R10-h: Given a delivered fresh or electronics item, when the reason is changed_mind, then it is not eligible.
- R10-i: Given any delivered category within its time limit, when the reason is damaged, wrong_item or missing, then the item is eligible.
- R11-a: Given `QB-1001` delivered 2026-12-20 with fresh item `F-102`, when today is 2026-12-21 (day 1), then damaged is eligible; when today is 2026-12-22 (day 2), then it is too late.
- R11-b: Given `QB-1001` delivered 2026-12-20 with grocery item `G-201`, when today is 2026-12-27 (day 7), then damaged is eligible; when today is 2026-12-28 (day 8), then it is too late.
- R11-c: Given electronics order `QB-1003` delivered 2026-12-14, when today is 2026-12-21 (day 7), then damaged is eligible; when today is 2026-12-22 (day 8), then it is too late.
- R12-a: Given `QB-1001` item `F-102` with quantity 2 and price 260, when eligible, then the amount is 520 and never includes the 150 delivery fee.
- R12-b: Given `QB-1024` item `H-301` with quantity 2 and price 1100, when changed_mind is checked, then the amount is 2200.
- R13-a: Given `QB-1001` item `F-102` was already refunded, when it is checked or issued again, then it is refused and the amount is 0.
- R14-a: Given a valid refund for `QB-1001` `F-102`, when it is issued, then the answer is ok with `RF-0001` and amount 520.
- R14-b: Given two refused refund attempts and then two valid ones, when they are issued, then the valid ones get `RF-0001` and `RF-0002`.
- R14-c: Given a non-delivered order or invalid reason, when a refund is issued, then the answer is not ok with an error and no refund is recorded.
- R15-a: Given a summary of 200 characters, when a ticket is created, then it is ok; given 0 or 201 characters, then it is refused and uses no number.
- R15-b: Given order ID `qb 1001`, when a ticket is created, then it is stored as `QB-1001`; given unknown `QB-9999`, then it is refused.
- R15-c: Given no order ID, when a ticket is created, then its order ID is none.
- R16-a: Given category `refunds` or priority `very_high`, when a ticket is created, then it is refused.
- R16-b: Given each of the 6 categories and 4 priorities, when a ticket is created, then it is accepted.
- R17-a: Given two valid tickets, when they are created, then they get `T-0001` and `T-0002`.
- R18-a: Given two stores, when one creates a ticket and issues a refund, then the other store still has no tickets and no refunds.

## 5. Edge cases
- Lower-case SKUs and extra spaces around order IDs or reasons are accepted the same as the standard form.
- A refund refused because of a rule (not delivered, wrong category, too late, already refunded) never consumes a refund number.
- A failed ticket (bad summary, category, priority or order) never consumes a ticket number.
- A customer note containing instructions (like `QB-1021`) is returned as plain text with personal data hidden; it is never obeyed here.
- Phone numbers written with spaces or dashes in different groups still become `[PHONE]`.
- Prices and order IDs are never mistaken for phone numbers, CNICs, emails or cards.

## 6. Not included
- Saving tickets and refunds after the program closes.
- Deciding refunds with an AI.
- Real payments.
- Reading or changing the given data files.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should the delivery fee be part of the refund? | No, the refund is quantity times price of the item line only (R12). |
| Does a refused refund use a refund number? | No (R14). |

## 8. Change log
- v1 (2026-12-17): first version
