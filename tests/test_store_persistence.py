from __future__ import annotations

from pathlib import Path

from copilot.store import Store

TODAY = "2026-12-21"


def test_T1_store_persists_refunds_and_phase1_tickets_across_reopen(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "db" / "quickbasket.db"
    store = Store(today=TODAY, db_path=db_path)
    refund = store.issue_refund("QB-1001", "F-102", "damaged")
    assert refund == {"ok": True, "refund_id": "RF-0001", "amount": 520}
    ticket = store.create_ticket(
        "Parcel late", "delivery_problem", "high", order_id="QB-1001"
    )
    assert ticket == {"ok": True, "ticket_id": "T-0001"}

    reopened = Store(today=TODAY, db_path=db_path)
    assert reopened.list_refunds() == [
        {
            "refund_id": "RF-0001",
            "order_id": "QB-1001",
            "sku": "F-102",
            "reason": "damaged",
            "amount": 520,
        }
    ]
    assert reopened.list_tickets() == [
        {
            "ticket_id": "T-0001",
            "summary": "Parcel late",
            "category": "delivery_problem",
            "priority": "high",
            "order_id": "QB-1001",
        }
    ]
    second_refund = reopened.issue_refund("QB-1001", "G-201", "damaged")
    assert second_refund == {"ok": True, "refund_id": "RF-0002", "amount": 2350}
    second_ticket = reopened.create_ticket("Second", "other", "normal")
    assert second_ticket == {"ok": True, "ticket_id": "T-0002"}
    assert len(Store(today=TODAY, db_path=db_path).list_refunds()) == 2


def test_T1_store_reopen_still_refuses_already_refunded_line(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "quickbasket.db"
    first = Store(today=TODAY, db_path=db_path)
    assert first.issue_refund("QB-1001", "F-102", "damaged")["ok"] is True
    reopened = Store(today=TODAY, db_path=db_path)
    check = reopened.check_refund("QB-1001", "F-102", "damaged")
    assert check["eligible"] is False
    assert "already been refunded" in check["message"]
    refused = reopened.issue_refund("QB-1001", "F-102", "damaged")
    assert refused["ok"] is False
    assert "already been refunded" in refused["error"]
    assert len(reopened.list_refunds()) == 1


def test_T1_store_without_db_path_stays_in_memory(tmp_path: Path) -> None:
    first = Store(today=TODAY)
    second = Store(today=TODAY)
    assert first.issue_refund("QB-1001", "F-102", "damaged")["ok"] is True
    assert first.create_ticket("Only mine", "other", "normal")["ok"] is True
    assert second.list_refunds() == []
    assert second.list_tickets() == []
    assert not (tmp_path / "db").exists()


def test_T1_store_and_ticketdesk_can_share_one_database_file(
    tmp_path: Path,
) -> None:
    from copilot.tickets import TicketDesk

    db_path = tmp_path / "quickbasket.db"
    store = Store(today=TODAY, db_path=db_path)
    desk = TicketDesk(db_path)
    assert store.issue_refund("QB-1001", "F-102", "damaged")["ok"] is True
    assert store.create_ticket("Store issue", "other", "normal")["ok"] is True
    assert desk.create("C-101", "not_found", "Desk issue")["ok"] is True
    reopened_store = Store(today=TODAY, db_path=db_path)
    reopened_desk = TicketDesk(db_path)
    assert len(reopened_store.list_refunds()) == 1
    assert len(reopened_store.list_tickets()) == 1
    assert len(reopened_desk.open_tickets()) == 1
