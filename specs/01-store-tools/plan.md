# Plan: Store tools and privacy

- Spec: specs/01-store-tools/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Put all business rules in plain Python with no AI. `copilot/safety.py` holds the personal-data masking (R5) used everywhere. `copilot/store.py` loads the given JSON files read-only and keeps each store's refunds and tickets in instance lists, so two stores never share anything. Order IDs and reasons are cleaned first, then every rule is checked in rule-number order. `issue_refund` calls `check_refund` again before writing a refund. Tests use only plain Python with fixed `today` dates and need no `.env`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/safety.py | new | `mask_pii(text)`: replaces phone, CNIC, email and card with `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]` |
| copilot/store.py | new | `normalize_order_id(text)` and the `Store` class with orders, products, refunds and tickets |
| tests/test_store.py | new | tests for R1 to R18 |

## 3. Data
Files are read from `data_dir` but never changed. Per-store state starts empty:
```python
refunds = [{"refund_id": "RF-0001", "order_id": "QB-1001", "sku": "F-102", "reason": "damaged", "amount": 520}]
tickets = [{"ticket_id": "T-0001", "summary": "Parcel not delivered", "category": "delivery_problem", "priority": "high", "order_id": "QB-1005"}]
```
`get_order` returns a fresh dict built from the order file plus the product file:
```python
{"order_id": "QB-1001", "customer_name": "Ayesha Siddiqui", "phone": "0300-*****67", "area": "Gulshan-e-Iqbal",
 "note": "", "status": "delivered", "placed_on": "2026-12-19", "delivered_on": "2026-12-20",
 "items": [{"sku": "F-102", "name": "Fresh milk (1 litre)", "category": "fresh", "qty": 2, "price": 260, "line_total": 520}],
 "delivery_fee": 150, "total": 3020}
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| mask_pii(text) | text | same text with PII labels; email, then phone, CNIC, card | R5, R3, R4 |
| normalize_order_id(text) | text | `"QB-1001"` or `None` | R1 |
| Store(data_dir="data", today=None) | data folder, date text (None means `store_today()`) | store with empty refunds and tickets | R18 |
| store.get_order(order_id) | order ID in any form | order dict as above, or `None` | R1–R4 |
| store.find_products(query) | text | at most 5 product dicts (`sku`, `name`, `category`, `price`, `in_stock`) | R6 |
| store.check_refund(order_id, sku, reason) | inputs | `{"eligible": bool, "amount": int, "message": str}` | R7–R13 |
| store.issue_refund(order_id, sku, reason) | inputs | `{"ok": True, "refund_id": "RF-0001", "amount": int}` or `{"ok": False, "error": str}` | R13, R14 |
| store.create_ticket(summary, category, priority, order_id=None) | inputs | `{"ok": True, "ticket_id": "T-0001"}` or `{"ok": False, "error": str}` | R15–R17 |
| store.list_tickets() | none | list of ticket dicts | R15–R18 |
| store.list_refunds() | none | list of refund dicts | R14, R18 |

Refund checks run in this order: order exists and is delivered (R7), SKU in order (R8), reason valid (R9), reason fits category (R10), within time limit (R11), not already refunded (R13); amount is qty × price (R12).

## 5. Screens
None in this feature. The terminal chat comes in Feature 2.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| test_R1a_order_id_forms_are_normalized | R1-a | tests/test_store.py |
| test_R1b_space_and_hash_forms | R1-b | tests/test_store.py |
| test_R1c_non_order_ids_return_none | R1-c | tests/test_store.py |
| test_R2a_get_order_returns_full_order | R2-a | tests/test_store.py |
| test_R2b_unknown_order_returns_none | R2-b | tests/test_store.py |
| test_R3a_phone_is_masked | R3-a | tests/test_store.py |
| test_R4a_note_phone_is_masked | R4-a | tests/test_store.py |
| test_R5a_phone_is_labeled | R5-a | tests/test_store.py |
| test_R5b_phone_formats_are_labeled | R5-b | tests/test_store.py |
| test_R5c_cnic_is_labeled | R5-c | tests/test_store.py |
| test_R5d_email_is_labeled | R5-d | tests/test_store.py |
| test_R5e_card_formats_are_labeled | R5-e | tests/test_store.py |
| test_R5f_order_ids_and_prices_stay_same | R5-f | tests/test_store.py |
| test_R6a_search_by_name_ignores_case | R6-a | tests/test_store.py |
| test_R6b_search_by_sku_part | R6-b | tests/test_store.py |
| test_R6c_empty_search_returns_nothing | R6-c | tests/test_store.py |
| test_R6d_search_returns_at_most_five | R6-d | tests/test_store.py |
| test_R7a_not_delivered_order_cannot_be_refunded | R7-a | tests/test_store.py |
| test_R8a_sku_not_in_order_is_refused | R8-a | tests/test_store.py |
| test_R8b_sku_is_not_case_sensitive | R8-b | tests/test_store.py |
| test_R9a_reason_capitals_and_separators | R9-a | tests/test_store.py |
| test_R9b_unknown_reason_is_refused | R9-b | tests/test_store.py |
| test_R10a_expired_fresh_is_allowed | R10-a | tests/test_store.py |
| test_R10b_expired_grocery_is_allowed | R10-b | tests/test_store.py |
| test_R10c_expired_household_is_refused | R10-c | tests/test_store.py |
| test_R10d_expired_electronics_is_refused | R10-d | tests/test_store.py |
| test_R10e_not_working_electronics_is_allowed | R10-e | tests/test_store.py |
| test_R10f_not_working_other_categories_refused | R10-f | tests/test_store.py |
| test_R10g_changed_mind_grocery_household_allowed | R10-g | tests/test_store.py |
| test_R10h_changed_mind_fresh_electronics_refused | R10-h | tests/test_store.py |
| test_R10i_damaged_wrong_missing_all_categories | R10-i | tests/test_store.py |
| test_R11a_fresh_day_1_fine_day_2_too_late | R11-a | tests/test_store.py |
| test_R11b_day_7_fine_day_8_too_late | R11-b | tests/test_store.py |
| test_R11c_electronics_day_7_fine_day_8_too_late | R11-c | tests/test_store.py |
| test_R12a_amount_is_qty_times_price_no_delivery_fee | R12-a | tests/test_store.py |
| test_R12b_amount_uses_quantity | R12-b | tests/test_store.py |
| test_R13a_item_line_refunded_only_once | R13-a | tests/test_store.py |
| test_R14a_issue_refund_returns_number_and_amount | R14-a | tests/test_store.py |
| test_R14b_refused_attempts_use_no_number | R14-b | tests/test_store.py |
| test_R14c_issue_refund_rechecks_rules | R14-c | tests/test_store.py |
| test_R15a_summary_length_is_1_to_200 | R15-a | tests/test_store.py |
| test_R15b_ticket_order_id_is_checked | R15-b | tests/test_store.py |
| test_R15c_ticket_without_order_has_none | R15-c | tests/test_store.py |
| test_R16a_bad_category_or_priority_refused | R16-a | tests/test_store.py |
| test_R16b_all_categories_and_priorities_accepted | R16-b | tests/test_store.py |
| test_R17a_ticket_numbers_increase | R17-a | tests/test_store.py |
| test_R18a_stores_do_not_share_refunds_or_tickets | R18-a | tests/test_store.py |

## 7. Risks
- Phone regex may swallow order IDs or prices: keep digit boundaries and test R5-f.
- Time limit could be off by one: test day 1/2 and day 7/8 with explicit `today` dates.
- Refund number could be consumed by a refused attempt: count only successful refunds; test R14-b.
- Mutating given data: always return fresh copies; test calling `get_order` twice gives the same result.
