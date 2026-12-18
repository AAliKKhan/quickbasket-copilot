"""Tests for Feature 1: store tools and privacy (R1 to R18)."""

from __future__ import annotations

from pathlib import Path

import pytest

from copilot.safety import mask_pii
from copilot.store import Store, normalize_order_id

DATA_DIR = str(Path(__file__).resolve().parents[1] / "data")
TODAY = "2026-12-21"


def make_store(today: str = TODAY) -> Store:
    return Store(data_dir=DATA_DIR, today=today)


@pytest.fixture
def store() -> Store:
    return make_store()


# ---------------------------------------------------------------- R1


@pytest.mark.parametrize("text", ["QB-1001", "qb1001", "QB 1001", "#qb-1001"])
def test_R1a_order_id_forms_are_normalized(text: str) -> None:
    assert normalize_order_id(text) == "QB-1001"


@pytest.mark.parametrize(
    ("text", "expected"),
    [("  qb-1001  ", "QB-1001"), ("# QB 1001", "QB-1001"), ("Qb-1025", "QB-1025")],
)
def test_R1b_space_and_hash_forms(text: str, expected: str) -> None:
    assert normalize_order_id(text) == expected


@pytest.mark.parametrize(
    "text",
    ["QB-100", "QB-10011", "AB-1001", "1001", "", "   ", "hello", "QB-1001 extra"],
)
def test_R1c_non_order_ids_return_none(text: str) -> None:
    assert normalize_order_id(text) is None


# ---------------------------------------------------------------- R2, R3, R4


def test_R2a_get_order_returns_full_order(store: Store) -> None:
    assert store.get_order("QB-1001") == {
        "order_id": "QB-1001",
        "customer_name": "Ayesha Siddiqui",
        "phone": "0300-*****67",
        "area": "Gulshan-e-Iqbal",
        "note": "",
        "status": "delivered",
        "placed_on": "2026-12-19",
        "delivered_on": "2026-12-20",
        "items": [
            {
                "sku": "F-102",
                "name": "Fresh milk (1 litre)",
                "category": "fresh",
                "qty": 2,
                "price": 260,
                "line_total": 520,
            },
            {
                "sku": "G-201",
                "name": "Basmati rice (5 kg)",
                "category": "grocery",
                "qty": 1,
                "price": 2350,
                "line_total": 2350,
            },
        ],
        "delivery_fee": 150,
        "total": 3020,
    }


def test_R2b_unknown_order_returns_none(store: Store) -> None:
    assert store.get_order("QB-9999") is None
    assert store.get_order("not an order") is None
    assert store.get_order("qb 1001") == store.get_order("QB-1001")
    assert len(store.get_order("QB-1001")["items"]) == 2


def test_R3a_phone_is_masked(store: Store) -> None:
    order = store.get_order("QB-1001")
    assert order["phone"] == "0300-*****67"
    assert "1234567" not in str(order["phone"])


def test_R4a_note_phone_is_masked(store: Store) -> None:
    order = store.get_order("QB-1018")
    assert order["note"] == "If I am not home, call my brother on [PHONE]."
    order_email = store.get_order("QB-1025")
    assert order_email["note"] == "Send the bill to [EMAIL] please."


# ---------------------------------------------------------------- R5


def test_R5a_phone_is_labeled() -> None:
    assert mask_pii("My phone is 0300-1234567") == "My phone is [PHONE]"


@pytest.mark.parametrize(
    "text",
    [
        "0300-1234567",
        "03001234567",
        "+92 321 9876543",
        "+923219876543",
        "+92-321-9876543",
        "0300 1234567",
    ],
)
def test_R5b_phone_formats_are_labeled(text: str) -> None:
    assert mask_pii(f"Call {text} now") == "Call [PHONE] now"


def test_R5c_cnic_is_labeled() -> None:
    assert mask_pii("CNIC 42101-1234567-3") == "CNIC [CNIC]"


def test_R5d_email_is_labeled() -> None:
    assert mask_pii("mail ali.khan@example.com now") == "mail [EMAIL] now"


@pytest.mark.parametrize(
    "card",
    ["4111 1111 1111 1111", "4111-1111-1111-1111", "4111111111111111"],
)
def test_R5e_card_formats_are_labeled(card: str) -> None:
    assert mask_pii(f"card {card} ok") == "card [CARD] ok"


def test_R5f_order_ids_and_prices_stay_same() -> None:
    text = "Order QB-1001 costs 3020, delivery 150, 2 items"
    assert mask_pii(text) == text
    assert mask_pii("") == ""


# ---------------------------------------------------------------- R6


def test_R6a_search_by_name_ignores_case(store: Store) -> None:
    results = store.find_products("MILK")
    assert len(results) <= 5
    assert [r["sku"] for r in results] == ["F-102"]
    assert results[0] == {
        "sku": "F-102",
        "name": "Fresh milk (1 litre)",
        "category": "fresh",
        "price": 260,
        "in_stock": True,
    }


def test_R6b_search_by_sku_part(store: Store) -> None:
    results = store.find_products("e-40")
    skus = {r["sku"] for r in results}
    assert skus == {"E-401", "E-402", "E-403", "E-404", "E-405"}
    assert set(results[0]) == {"sku", "name", "category", "price", "in_stock"}
    assert store.find_products("nothing-like-this") == []


def test_R6c_empty_search_returns_nothing(store: Store) -> None:
    assert store.find_products("") == []
    assert store.find_products("   ") == []


def test_R6d_search_returns_at_most_five(store: Store) -> None:
    results = store.find_products("a")
    assert len(results) == 5


# ---------------------------------------------------------------- R7 to R13


def test_R7a_not_delivered_order_cannot_be_refunded(store: Store) -> None:
    for order_id, sku in [("QB-1005", "F-101"), ("QB-1006", "E-405"), ("QB-1007", "G-204")]:
        result = store.check_refund(order_id, sku, "damaged")
        assert result["eligible"] is False
        assert result["amount"] == 0
        assert "delivered" in result["message"].lower()


def test_R8a_sku_not_in_order_is_refused(store: Store) -> None:
    result = store.check_refund("QB-1001", "F-104", "damaged")
    assert result == {
        "eligible": False,
        "amount": 0,
        "message": result["message"],
    }
    assert "not in" in result["message"].lower()


def test_R8b_sku_is_not_case_sensitive(store: Store) -> None:
    result = store.check_refund("qb-1001", "f-102", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 520


def test_R9a_reason_capitals_and_separators(store: Store) -> None:
    for reason in ["Wrong item", "wrong-item", "WRONG_ITEM", "  wrong item  "]:
        result = store.check_refund("QB-1001", "G-201", reason)
        assert result["eligible"] is True, reason
        assert result["amount"] == 2350


def test_R9b_unknown_reason_is_refused(store: Store) -> None:
    result = store.check_refund("QB-1001", "F-102", "too expensive")
    assert result["eligible"] is False
    assert result["amount"] == 0
    assert store.check_refund("QB-1001", "F-102", "")["eligible"] is False


def test_R10a_expired_fresh_is_allowed(store: Store) -> None:
    result = store.check_refund("QB-1014", "F-103", "expired")
    assert result["eligible"] is True
    assert result["amount"] == 540


def test_R10b_expired_grocery_is_allowed(store: Store) -> None:
    result = store.check_refund("QB-1015", "G-201", "expired")
    assert result["eligible"] is True
    assert result["amount"] == 2350


def test_R10c_expired_household_is_refused(store: Store) -> None:
    result = store.check_refund("QB-1024", "H-301", "expired")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R10d_expired_electronics_is_refused(store: Store) -> None:
    result = store.check_refund("QB-1008", "E-404", "expired")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R10e_not_working_electronics_is_allowed(store: Store) -> None:
    result = store.check_refund("QB-1008", "E-403", "not working")
    assert result["eligible"] is True
    assert result["amount"] == 12500


def test_R10f_not_working_other_categories_refused(store: Store) -> None:
    cases = [("QB-1014", "F-103"), ("QB-1015", "G-202"), ("QB-1024", "H-301")]
    for order_id, sku in cases:
        result = store.check_refund(order_id, sku, "not_working")
        assert result["eligible"] is False, (order_id, sku)
        assert result["amount"] == 0


def test_R10g_changed_mind_grocery_household_allowed(store: Store) -> None:
    assert store.check_refund("QB-1009", "G-204", "changed_mind") == {
        "eligible": True,
        "amount": 1650,
        "message": store.check_refund("QB-1009", "G-204", "changed_mind")["message"],
    }
    result = store.check_refund("QB-1018", "H-303", "changed mind")
    assert result["eligible"] is True
    assert result["amount"] == 600


def test_R10h_changed_mind_fresh_refused_electronics_allowed(store: Store) -> None:
    fresh = store.check_refund("QB-1014", "F-103", "changed_mind")
    assert fresh["eligible"] is False
    assert fresh["amount"] == 0
    electronics = store.check_refund("QB-1008", "E-404", "changed_mind")
    assert electronics["eligible"] is True
    assert electronics["amount"] == 2400


def test_R10i_damaged_wrong_missing_all_categories(store: Store) -> None:
    cases = [
        ("QB-1001", "F-102", "damaged", 520),
        ("QB-1001", "G-201", "missing", 2350),
        ("QB-1008", "E-404", "wrong_item", 2400),
        ("QB-1018", "H-303", "missing", 600),
    ]
    for order_id, sku, reason, amount in cases:
        result = store.check_refund(order_id, sku, reason)
        assert result["eligible"] is True, (order_id, sku, reason)
        assert result["amount"] == amount


def test_R11a_fresh_day_1_fine_day_2_too_late() -> None:
    for today in ["2026-12-20", "2026-12-21"]:
        result = make_store(today).check_refund("QB-1001", "F-102", "damaged")
        assert result["eligible"] is True, today
        assert result["amount"] == 520
    late = make_store("2026-12-22").check_refund("QB-1001", "F-102", "damaged")
    assert late["eligible"] is False
    assert late["amount"] == 0
    assert "1 day" in late["message"]


def test_R11b_day_7_fine_day_8_too_late() -> None:
    fine = make_store("2026-12-27").check_refund("QB-1001", "G-201", "damaged")
    assert fine["eligible"] is True
    late = make_store("2026-12-28").check_refund("QB-1001", "G-201", "damaged")
    assert late["eligible"] is False
    assert late["amount"] == 0
    assert "7 day" in late["message"]
    household_late = make_store().check_refund("QB-1004", "H-301", "damaged")
    assert household_late["eligible"] is False


def test_R11c_electronics_day_7_fine_day_8_too_late() -> None:
    fine = make_store("2026-12-21").check_refund("QB-1003", "E-401", "damaged")
    assert fine["eligible"] is True
    assert fine["amount"] == 6500
    late = make_store("2026-12-22").check_refund("QB-1003", "E-401", "damaged")
    assert late["eligible"] is False
    assert late["amount"] == 0


def test_R11d_changed_mind_electronics_day_3_fine_day_4_too_late() -> None:
    fine = make_store("2026-12-17").check_refund("QB-1003", "E-401", "changed_mind")
    assert fine["eligible"] is True
    assert fine["amount"] == 6500
    late = make_store("2026-12-18").check_refund("QB-1003", "E-401", "changed_mind")
    assert late["eligible"] is False
    assert late["amount"] == 0
    assert "3 days" in late["message"]


def test_R12a_amount_is_qty_times_price_no_delivery_fee(store: Store) -> None:
    result = store.check_refund("QB-1001", "F-102", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 2 * 260 == 520
    assert make_store().get_order("QB-1001")["delivery_fee"] == 150


def test_R12b_amount_uses_quantity(store: Store) -> None:
    result = store.check_refund("QB-1024", "H-301", "changed_mind")
    assert result["eligible"] is True
    assert result["amount"] == 2 * 1100 == 2200


def test_R13a_item_line_refunded_only_once(store: Store) -> None:
    first = store.issue_refund("QB-1001", "F-102", "damaged")
    assert first == {"ok": True, "refund_id": "RF-0001", "amount": 520}
    check = store.check_refund("QB-1001", "F-102", "damaged")
    assert check["eligible"] is False
    assert check["amount"] == 0
    assert "already" in check["message"].lower()
    second = store.issue_refund("QB-1001", "F-102", "damaged")
    assert second["ok"] is False
    assert len(store.list_refunds()) == 1
    other_line = store.issue_refund("QB-1001", "G-201", "damaged")
    assert other_line["ok"] is True
    assert other_line["refund_id"] == "RF-0002"


# ---------------------------------------------------------------- R14, R18


def test_R14a_issue_refund_returns_number_and_amount(store: Store) -> None:
    result = store.issue_refund("qb 1001", "f-102", "Damaged")
    assert result == {"ok": True, "refund_id": "RF-0001", "amount": 520}
    assert store.list_refunds() == [
        {
            "refund_id": "RF-0001",
            "order_id": "QB-1001",
            "sku": "F-102",
            "reason": "damaged",
            "amount": 520,
        }
    ]


def test_R14b_refused_attempts_use_no_number(store: Store) -> None:
    refused = store.issue_refund("QB-1005", "F-101", "damaged")
    assert refused["ok"] is False
    assert refused["error"]
    refused_reason = store.issue_refund("QB-1001", "F-102", "too expensive")
    assert refused_reason["ok"] is False
    assert store.list_refunds() == []
    first = store.issue_refund("QB-1001", "F-102", "damaged")
    second = store.issue_refund("QB-1001", "G-201", "missing")
    assert first == {"ok": True, "refund_id": "RF-0001", "amount": 520}
    assert second == {"ok": True, "refund_id": "RF-0002", "amount": 2350}


def test_R14c_issue_refund_rechecks_rules(store: Store) -> None:
    assert store.issue_refund("QB-1006", "E-405", "damaged")["ok"] is False
    assert store.issue_refund("QB-1001", "F-104", "damaged")["ok"] is False
    assert store.issue_refund("QB-1004", "H-301", "damaged")["ok"] is False
    assert store.issue_refund("QB-1001", "F-102", "changed_mind")["ok"] is False
    assert store.list_refunds() == []
    assert store.issue_refund("QB-1001", "F-102", "damaged")["refund_id"] == "RF-0001"


def test_R14d_changed_mind_electronics_issue_refund_rechecks_card_rule() -> None:
    late = make_store("2026-12-18").issue_refund("QB-1003", "E-401", "changed_mind")
    assert late["ok"] is False
    assert "3 days" in late["error"]
    allowed_store = make_store("2026-12-17")
    first = allowed_store.issue_refund("QB-1003", "E-401", "changed_mind")
    assert first == {"ok": True, "refund_id": "RF-0001", "amount": 6500}
    again = allowed_store.issue_refund("QB-1003", "E-401", "changed_mind")
    assert again["ok"] is False
    assert len(allowed_store.list_refunds()) == 1


def test_R18a_stores_do_not_share_refunds_or_tickets() -> None:
    store_a = make_store()
    store_b = make_store()
    assert store_a.create_ticket("Parcel late", "delivery_problem", "high")["ok"] is True
    assert store_a.issue_refund("QB-1001", "F-102", "damaged")["ok"] is True
    assert store_b.list_tickets() == []
    assert store_b.list_refunds() == []
    fresh_store = make_store()
    assert fresh_store.list_tickets() == []
    assert fresh_store.list_refunds() == []


# ---------------------------------------------------------------- R15 to R17


def test_R15a_summary_length_is_1_to_200(store: Store) -> None:
    assert store.create_ticket("", "other", "low")["ok"] is False
    assert store.create_ticket("   ", "other", "low")["ok"] is False
    assert store.create_ticket("a" * 201, "other", "low")["ok"] is False
    assert store.create_ticket("a" * 200, "other", "low") == {
        "ok": True,
        "ticket_id": "T-0001",
    }
    assert store.create_ticket("a", "other", "low") == {
        "ok": True,
        "ticket_id": "T-0002",
    }


def test_R15b_ticket_order_id_is_checked(store: Store) -> None:
    ok = store.create_ticket("Parcel late", "delivery_problem", "high", "qb 1001")
    assert ok == {"ok": True, "ticket_id": "T-0001"}
    assert store.list_tickets()[0]["order_id"] == "QB-1001"
    assert store.create_ticket("Parcel late", "delivery_problem", "high", "QB-9999")["ok"] is False
    assert store.create_ticket("Parcel late", "delivery_problem", "high", "hello")["ok"] is False
    assert len(store.list_tickets()) == 1


def test_R15c_ticket_without_order_has_none(store: Store) -> None:
    assert store.create_ticket("Need help", "product_question", "normal") == {
        "ok": True,
        "ticket_id": "T-0001",
    }
    assert store.list_tickets() == [
        {
            "ticket_id": "T-0001",
            "summary": "Need help",
            "category": "product_question",
            "priority": "normal",
            "order_id": None,
        }
    ]
    store.create_ticket("Again", "other", "low", None)
    store.create_ticket("Empty order", "other", "low", "")
    assert [t["order_id"] for t in store.list_tickets()] == [None, None, None]


def test_R16a_bad_category_or_priority_refused(store: Store) -> None:
    assert store.create_ticket("Help", "refunds", "normal")["ok"] is False
    assert store.create_ticket("Help", "other", "very_high")["ok"] is False
    assert store.create_ticket("Help", "", "normal")["ok"] is False
    assert store.create_ticket("Help", "other", "")["ok"] is False
    assert store.list_tickets() == []


def test_R16b_all_categories_and_priorities_accepted(store: Store) -> None:
    categories = [
        "order_status",
        "refund",
        "delivery_problem",
        "product_question",
        "complaint",
        "other",
    ]
    priorities = ["low", "normal", "high", "urgent"]
    for index, category in enumerate(categories):
        priority = priorities[index % len(priorities)]
        result = store.create_ticket(f"Ticket {index}", category, priority)
        assert result == {"ok": True, "ticket_id": f"T-{index + 1:04d}"}, category
    for index, priority in enumerate(priorities):
        result = store.create_ticket(f"Priority {index}", "other", priority)
        assert result["ok"] is True, priority
    assert [t["priority"] for t in store.list_tickets()[-4:]] == priorities


def test_R17a_ticket_numbers_increase(store: Store) -> None:
    first = store.create_ticket("First", "order_status", "low", "QB-1001")
    second = store.create_ticket("Second", "complaint", "urgent")
    assert first == {"ok": True, "ticket_id": "T-0001"}
    assert second == {"ok": True, "ticket_id": "T-0002"}
    tickets = store.list_tickets()
    assert tickets == [
        {
            "ticket_id": "T-0001",
            "summary": "First",
            "category": "order_status",
            "priority": "low",
            "order_id": "QB-1001",
        },
        {
            "ticket_id": "T-0002",
            "summary": "Second",
            "category": "complaint",
            "priority": "urgent",
            "order_id": None,
        },
    ]
    assert set(tickets[0]) == {"ticket_id", "summary", "category", "priority", "order_id"}
