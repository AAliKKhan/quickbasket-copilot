from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from copilot import cli
from copilot.customer_agent import create_customer_ticket, load_customers
from copilot.logs import read_events
from copilot.store import Store
from copilot.tickets import (
    MOVES,
    REASONS,
    STATUSES,
    TicketDesk,
    approve_refund_ticket,
    detect_handover,
    reject_refund_ticket,
)
from copilot.triage import TicketTriage
from tests.fakes import ScriptedChatModel

TODAY = "2026-12-21"


def _ticket(
    desk: TicketDesk,
    customer_id: str = "C-101",
    reason: str = "not_found",
    summary: str = "Parcel is late",
    **fields: Any,
) -> dict[str, Any]:
    return desk.create(customer_id, reason, summary, **fields)


def test_T1_ticketdesk_persists_tickets_and_numbering_across_reopen(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "desk" / "quickbasket.db"
    desk = TicketDesk(db_path)
    first = _ticket(desk, order_id="QB-1001", category="delivery_problem")
    assert first == {
        "ok": True,
        "ticket_id": "T-0001",
        "status": "open",
        "existing": False,
    }
    desk.reply("T-0001", "We are checking.")
    desk.add_note("T-0001", "Called rider.")

    reopened = TicketDesk(db_path)
    stored = reopened.get("T-0001")
    assert stored is not None
    assert stored["summary"] == "Parcel is late"
    assert stored["order_id"] == "QB-1001"
    assert stored["status"] == "waiting_on_customer"
    assert stored["staff_reply"] == "We are checking."
    assert "Called rider." in stored["internal_note"]
    second = _ticket(reopened, customer_id="C-102", summary="Other issue")
    assert second["ticket_id"] == "T-0002"
    assert len(reopened.open_tickets()) == 2
    assert TicketDesk(":memory:").get("T-0001") is None


def test_T1_missing_parent_folder_is_created(tmp_path: Path) -> None:
    db_path = tmp_path / "nested" / "folder" / "tickets.db"
    desk = TicketDesk(db_path)
    assert _ticket(desk)["ok"] is True
    assert db_path.exists()
    with sqlite3.connect(db_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
    assert count == 1


def test_T2_ticket_has_all_fields_and_refund_fields(tmp_path: Path) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    created = desk.create(
        "C-101",
        "refund_review",
        "Refund review for order QB-1003, item E-401.",
        category="refund",
        order_id="QB-1003",
        chat_summary="My phone stopped working.",
        refund={"sku": "e-401", "amount": 6500, "refund_reason": "damaged"},
    )
    assert created["ok"] is True
    ticket = desk.get("T-0001")
    assert ticket is not None
    expected_keys = {
        "ticket_id",
        "customer_id",
        "order_id",
        "category",
        "priority",
        "status",
        "reason",
        "summary",
        "chat_summary",
        "created_at",
        "updated_at",
        "staff_reply",
        "internal_note",
        "language",
        "needs_human",
        "sku",
        "amount",
        "refund_reason",
    }
    assert set(ticket) == expected_keys
    assert ticket["ticket_id"] == "T-0001"
    assert ticket["customer_id"] == "C-101"
    assert ticket["order_id"] == "QB-1003"
    assert ticket["category"] == "refund"
    assert ticket["priority"] == "high"
    assert ticket["status"] == "open"
    assert ticket["reason"] == "refund_review"
    assert ticket["summary"] == "Refund review for order QB-1003, item E-401."
    assert ticket["chat_summary"] == "My phone stopped working."
    assert ticket["staff_reply"] is None
    assert ticket["internal_note"] == ""
    assert ticket["sku"] == "E-401"
    assert ticket["amount"] == 6500
    assert ticket["refund_reason"] == "damaged"
    assert "T" in ticket["created_at"]
    assert "T" in ticket["updated_at"]


def test_T2_chat_summary_is_masked_and_cut_to_500_chars(tmp_path: Path) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    text = "Call 0300-1234567 or email ali@example.com card 4111 1111 1111 1111. "
    _ticket(desk, chat_summary=text * 20)
    ticket = desk.get("T-0001")
    assert ticket is not None
    assert len(ticket["chat_summary"]) <= 500
    assert "0300-1234567" not in ticket["chat_summary"]
    assert "ali@example.com" not in ticket["chat_summary"]
    assert "4111 1111 1111 1111" not in ticket["chat_summary"]


@pytest.mark.parametrize(
    ("summary", "category", "priority"),
    [
        ("", "other", None),
        ("   ", "other", None),
        ("x" * 201, "other", None),
        ("ok", "bad", None),
        ("ok", "other", "sometimes"),
    ],
)
def test_T2_create_rejects_bad_summary_category_priority_and_order(
    tmp_path: Path, summary: str, category: str, priority: str | None
) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    result = desk.create("C-101", "not_found", summary, category=category, priority=priority)
    assert result["ok"] is False
    assert result["error"]
    assert desk.open_tickets() == []
    bad_customer = desk.create(" ", "not_found", "valid summary")
    assert bad_customer["ok"] is False
    bad_reason = desk.create("C-101", "unknown", "valid summary")
    assert bad_reason["ok"] is False
    bad_order = _ticket(desk, order_id="not-an-order")
    assert bad_order["ok"] is False
    assert desk.open_tickets() == []


def test_T2_unknown_or_malformed_ticket_id_returns_none(tmp_path: Path) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    assert desk.get("T-9999") is None
    assert desk.get("not-a-ticket") is None
    assert desk.get("T-1") is None


def test_T3_status_moves_follow_table_and_refuse_invalid_moves(
    tmp_path: Path,
) -> None:
    expected = {
        "open": {"in_progress", "waiting_on_customer", "resolved"},
        "in_progress": {"waiting_on_customer", "resolved"},
        "waiting_on_customer": {"in_progress", "resolved"},
        "resolved": {"closed", "in_progress"},
        "closed": set(),
    }
    assert MOVES == expected
    assert STATUSES == (
        "open",
        "in_progress",
        "waiting_on_customer",
        "resolved",
        "closed",
    )
    for start_status in STATUSES:
        for next_status in STATUSES:
            desk = TicketDesk(tmp_path / f"{start_status}-{next_status}.db")
            _ticket(desk)
            current = start_status
            if start_status != "open":
                path = {
                    "in_progress": ["in_progress"],
                    "waiting_on_customer": ["waiting_on_customer"],
                    "resolved": ["resolved"],
                    "closed": ["resolved", "closed"],
                }[start_status]
                for step in path:
                    assert desk.set_status("T-0001", step)["ok"] is True
                    current = step
            before = desk.get("T-0001")
            assert before is not None
            result = desk.set_status("T-0001", next_status)
            after = desk.get("T-0001")
            assert after is not None
            if next_status in expected[current]:
                assert result == {"ok": True}
                assert after["status"] == next_status
                assert after["updated_at"] >= before["updated_at"]
            else:
                assert result["ok"] is False
                assert result["error"]
                assert after["status"] == current


def test_T3_unknown_status_and_missing_ticket_are_refused(tmp_path: Path) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    _ticket(desk)
    bad = desk.set_status("T-0001", "done")
    assert bad["ok"] is False
    assert "Status must be one of:" in bad["error"]
    missing = desk.set_status("T-9999", "resolved")
    assert missing["ok"] is False
    assert "not found" in missing["error"]


def test_T4_T5_reasons_priority_and_person_phrases_unchanged(tmp_path: Path) -> None:
    assert REASONS == {
        "not_found": "normal",
        "asked_for_human": "normal",
        "refund_review": "high",
        "safety": "urgent",
        "legal": "high",
        "chat_flagged": "high",
        "tool_error": "normal",
    }
    desk = TicketDesk(tmp_path / "tickets.db")
    assert _ticket(desk, reason="safety")["ticket_id"] == "T-0001"
    assert desk.get("T-0001")["priority"] == "urgent"
    assert _ticket(desk, reason="asked_for_human", priority="low", summary="a")[
        "ticket_id"
    ] == "T-0002"
    assert desk.get("T-0002")["priority"] == "normal"
    assert _ticket(desk, reason="refund_review", priority="urgent", summary="b")[
        "ticket_id"
    ] == "T-0003"
    assert desk.get("T-0003")["priority"] == "urgent"
    assert detect_handover("I need A   REAL   PERSON now") == "asked_for_human"
    assert detect_handover("There is smoke and legal action") == "safety"


def test_T7_duplicate_open_ticket_returns_existing_and_adds_masked_note(
    tmp_path: Path,
) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    first = _ticket(desk, order_id="QB-1001", category="delivery_problem")
    second = desk.create(
        "C-101",
        "not_found",
        "Second contact",
        category="delivery_problem",
        order_id="QB-1001",
    )
    assert second == {
        "ok": True,
        "ticket_id": first["ticket_id"],
        "status": "open",
        "existing": True,
    }
    ticket = desk.get("T-0001")
    assert ticket is not None
    assert "Second contact" in ticket["internal_note"]
    assert len(desk.open_tickets()) == 1
    desk.add_note("T-0001", "Phone 0300-1234567")
    noted = desk.get("T-0001")
    assert noted is not None
    assert "0300-1234567" not in noted["internal_note"]
    assert len(TicketDesk(desk.db_path).open_tickets()) == 1


def test_T7_duplicate_without_order_is_per_reason_and_missing_note_fails(
    tmp_path: Path,
) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    _ticket(desk, reason="not_found", summary="No order found")
    same = _ticket(desk, reason="not_found", summary="Still no order")
    assert same["existing"] is True
    other = _ticket(desk, reason="asked_for_human", summary="Human please")
    assert other["ticket_id"] == "T-0002"
    assert other["existing"] is False
    different_order = _ticket(desk, order_id="QB-1002")
    assert different_order["ticket_id"] == "T-0003"
    assert desk.reply("T-9999", "Hello")["ok"] is False
    assert desk.add_note("T-9999", "Hello")["ok"] is False


def test_T7_resolved_ticket_does_not_block_new_ticket(tmp_path: Path) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    first = _ticket(desk, order_id="QB-1001")
    assert desk.set_status("T-0001", "resolved")["ok"] is True
    second = _ticket(desk, order_id="QB-1001", summary="New issue")
    assert first["ticket_id"] == "T-0001"
    assert second["ticket_id"] == "T-0002"
    assert second["existing"] is False


def test_T10_for_customer_is_scoped_and_returns_only_safe_fields(
    tmp_path: Path,
) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    _ticket(desk, customer_id="C-101", summary="Mine")
    _ticket(desk, customer_id="C-102", order_id="QB-1002", summary="Theirs")
    desk.add_note("T-0001", "private internal note")
    desk.reply("T-0001", "We are checking.")
    own = desk.for_customer("C-101")
    assert len(own) == 1
    assert own[0] == {
        "ticket_id": "T-0001",
        "status": "waiting_on_customer",
        "summary": "Mine",
        "order_id": None,
        "staff_reply": "We are checking.",
    }
    assert set(own[0]) == {
        "ticket_id",
        "status",
        "summary",
        "order_id",
        "staff_reply",
    }
    assert desk.for_customer("C-999") == []


def test_T11_open_tickets_are_urgent_first_then_oldest_first(
    tmp_path: Path,
) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    _ticket(desk, customer_id="C-101", reason="not_found", summary="normal old")
    _ticket(desk, customer_id="C-102", reason="not_found", summary="normal old 2")
    _ticket(desk, customer_id="C-103", reason="not_found", summary="urgent new", priority="urgent")
    _ticket(desk, customer_id="C-104", reason="refund_review", summary="high ticket")
    _ticket(desk, customer_id="C-105", reason="safety", summary="urgent ticket")
    _ticket(desk, customer_id="C-106", reason="not_found", summary="resolved")
    desk.set_status("T-0006", "resolved")
    _ticket(desk, customer_id="C-107", reason="not_found", summary="closed")
    desk.set_status("T-0007", "resolved")
    desk.set_status("T-0007", "closed")
    ordered = TicketDesk(desk.db_path).open_tickets()
    assert [ticket["ticket_id"] for ticket in ordered] == [
        "T-0003",
        "T-0005",
        "T-0004",
        "T-0001",
        "T-0002",
    ]
    assert [ticket["priority"] for ticket in ordered] == [
        "urgent",
        "urgent",
        "high",
        "normal",
        "normal",
    ]


def test_T11_approve_refund_ticket_pays_once_and_resolves(tmp_path: Path) -> None:
    db_path = tmp_path / "quickbasket.db"
    desk = TicketDesk(db_path)
    store = Store(today=TODAY, db_path=db_path)
    created = desk.create(
        "C-101",
        "refund_review",
        "Refund review for order QB-1003, item E-401.",
        category="refund",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "damaged"},
    )
    assert created["ok"] is True
    first = approve_refund_ticket(desk, store, "T-0001")
    assert first == {"ok": True, "refund_id": "RF-0001", "amount": 6500}
    ticket = desk.get("T-0001")
    assert ticket is not None
    assert ticket["status"] == "resolved"
    assert store.list_refunds() == [
        {
            "refund_id": "RF-0001",
            "order_id": "QB-1003",
            "sku": "E-401",
            "reason": "damaged",
            "amount": 6500,
        }
    ]
    second = approve_refund_ticket(desk, store, "T-0001")
    assert second["ok"] is False
    assert len(store.list_refunds()) == 1
    reopened = Store(today=TODAY, db_path=db_path)
    assert len(reopened.list_refunds()) == 1


def test_T11_approve_refund_ticket_refuses_when_no_longer_eligible(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "quickbasket.db"
    desk = TicketDesk(db_path)
    store = Store(today=TODAY, db_path=db_path)
    desk.create(
        "C-101",
        "refund_review",
        "Refund review for order QB-1003, item E-401.",
        category="refund",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "damaged"},
    )
    late = Store(today="2026-12-22", db_path=db_path)
    result = approve_refund_ticket(desk, late, "T-0001")
    assert result["ok"] is False
    assert "refund window" in result["error"]
    assert store.list_refunds() == []
    ticket = desk.get("T-0001")
    assert ticket is not None
    assert ticket["status"] == "open"


def test_T11_approve_refund_ticket_refuses_non_refund_and_missing(
    tmp_path: Path,
) -> None:
    desk = TicketDesk(tmp_path / "desk.db")
    store = Store(today=TODAY, db_path=tmp_path / "store.db")
    _ticket(desk, reason="not_found")
    non_refund = approve_refund_ticket(desk, store, "T-0001")
    assert non_refund["ok"] is False
    assert desk.get("T-0001")["status"] == "open"
    missing = approve_refund_ticket(desk, store, "T-9999")
    assert missing["ok"] is False
    assert "not found" in missing["error"]
    assert store.list_refunds() == []


def test_T11_reject_refund_ticket_saves_reply_and_resolves(tmp_path: Path) -> None:
    desk = TicketDesk(tmp_path / "desk.db")
    desk.create(
        "C-101",
        "refund_review",
        "Refund review for order QB-1003, item E-401.",
        category="refund",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "damaged"},
    )
    result = reject_refund_ticket(desk, "T-0001", "Damage not confirmed")
    assert result == {"ok": True}
    ticket = TicketDesk(desk.db_path).get("T-0001")
    assert ticket is not None
    assert ticket["status"] == "resolved"
    assert "Damage not confirmed" in ticket["staff_reply"]
    assert reject_refund_ticket(desk, "T-9999", "No")["ok"] is False
    assert reject_refund_ticket(desk, "T-0001", " ")["ok"] is False


def test_T11_approve_refund_ticket_stays_resolved_when_reopen(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "quickbasket.db"
    desk = TicketDesk(db_path)
    store = Store(today=TODAY, db_path=db_path)
    desk.create(
        "C-101",
        "refund_review",
        "Refund review for order QB-1001, item G-201.",
        category="refund",
        order_id="QB-1001",
        refund={"sku": "G-201", "amount": 2350, "refund_reason": "damaged"},
    )
    assert approve_refund_ticket(desk, store, "T-0001")["ok"] is True
    reopened_desk = TicketDesk(db_path)
    reopened_store = Store(today=TODAY, db_path=db_path)
    assert reopened_desk.get("T-0001")["status"] == "resolved"
    assert len(reopened_store.list_refunds()) == 1
    refused = approve_refund_ticket(reopened_desk, reopened_store, "T-0001")
    assert refused["ok"] is False
    assert len(reopened_store.list_refunds()) == 1


def test_T11_staff_cli_commands_work_against_temporary_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "db" / "quickbasket.db"
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("STORE_TODAY", TODAY)
    desk = TicketDesk(db_path)
    desk.create(
        "C-101",
        "not_found",
        "Normal old issue",
        category="delivery_problem",
        order_id="QB-1001",
        chat_summary="Late parcel",
    )
    desk.create(
        "C-102",
        "safety",
        "Safety urgent issue",
        category="complaint",
        chat_summary="Not safe",
    )
    desk.create(
        "C-103",
        "refund_review",
        "Refund review for order QB-1003, item E-401.",
        category="refund",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "damaged"},
    )
    desk.create(
        "C-104",
        "refund_review",
        "Second refund review",
        category="refund",
        order_id="QB-1001",
        refund={"sku": "G-201", "amount": 2350, "refund_reason": "damaged"},
    )

    assert cli.main(["staff", "tickets"]) == 0
    listed = capsys.readouterr().out
    assert listed.index("T-0002") < listed.index("T-0003") < listed.index("T-0001")
    assert listed.index("T-0003") < listed.index("T-0004")

    assert cli.main(["staff", "ticket", "T-0001"]) == 0
    shown = capsys.readouterr().out
    for fragment in (
        "T-0001",
        "C-101",
        "QB-1001",
        "delivery_problem",
        "normal",
        "open",
        "not_found",
        "Normal old issue",
        "Late parcel",
    ):
        assert fragment in shown

    assert cli.main(["staff", "reply", "T-0001", "Your rider is on the way"]) == 0
    assert "waiting_on_customer" in capsys.readouterr().out
    replied = TicketDesk(db_path).get("T-0001")
    assert replied is not None
    assert replied["staff_reply"] == "Your rider is on the way"
    assert replied["status"] == "waiting_on_customer"

    assert cli.main(["staff", "status", "T-0001", "resolved"]) == 0
    assert "resolved" in capsys.readouterr().out
    assert TicketDesk(db_path).get("T-0001")["status"] == "resolved"

    assert cli.main(["staff", "approve", "T-0003"]) == 0
    approved = capsys.readouterr().out
    assert "RF-0001" in approved
    assert "6500" in approved
    assert "resolved" in approved
    approved_ticket = TicketDesk(db_path).get("T-0003")
    assert approved_ticket is not None
    assert approved_ticket["status"] == "resolved"
    assert len(Store(today=TODAY, db_path=db_path).list_refunds()) == 1

    assert cli.main(["staff", "reject", "T-0004", "Damage not confirmed"]) == 0
    rejected = capsys.readouterr().out
    assert "resolved" in rejected
    rejected_ticket = TicketDesk(db_path).get("T-0004")
    assert rejected_ticket is not None
    assert rejected_ticket["status"] == "resolved"
    assert "Damage not confirmed" in rejected_ticket["staff_reply"]
    assert len(Store(today=TODAY, db_path=db_path).list_refunds()) == 1


def test_T11_staff_cli_errors_return_nonzero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "desk.db"))
    monkeypatch.setenv("STORE_TODAY", TODAY)
    assert cli.main(["staff", "ticket", "T-9999"]) == 1
    assert "not found" in capsys.readouterr().out
    assert cli.main(["staff", "reply", "T-9999", "Hello"]) == 1
    assert "not found" in capsys.readouterr().out
    assert cli.main(["staff", "status", "T-9999", "resolved"]) == 1
    assert "not found" in capsys.readouterr().out
    assert cli.main(["staff", "approve", "T-9999"]) == 1
    assert "not found" in capsys.readouterr().out
    assert cli.main(["staff", "reject", "T-9999", "No"]) == 1
    assert "not found" in capsys.readouterr().out
    desk = TicketDesk(tmp_path / "desk.db")
    desk.create(
        "C-101",
        "not_found",
        "Not a refund",
        category="other",
        order_id="QB-1001",
    )
    assert cli.main(["staff", "approve", "T-0001"]) == 1
    assert "refund" in capsys.readouterr().out.lower()
    assert cli.main(["staff", "status", "T-0001", "closed"]) == 1
    assert "cannot move" in capsys.readouterr().out
    assert cli.main(["staff", "tickets"]) == 0
    assert capsys.readouterr().out.strip()


def test_T11_cli_show_refund_fields_and_empty_ticket_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "desk.db"
    monkeypatch.setenv("DB_PATH", str(db_path))
    assert cli.main(["staff", "tickets"]) == 0
    assert "No open tickets" in capsys.readouterr().out
    desk = TicketDesk(db_path)
    desk.create(
        "C-101",
        "refund_review",
        "Refund review",
        category="refund",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "damaged"},
        chat_summary="Damaged phone",
    )
    desk.set_triage("T-0001", "english", True)
    assert cli.main(["staff", "ticket", "T-0001"]) == 0
    shown = capsys.readouterr().out
    for fragment in ("E-401", "6500", "damaged", "english", "True"):
        assert fragment in shown


def test_T6_T12_customer_refund_review_creates_persisted_ticket(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "quickbasket.db"
    log_path = tmp_path / "logs" / "copilot.jsonl"
    desk = TicketDesk(db_path)
    store = Store(today=TODAY, db_path=db_path)
    model = ScriptedChatModel(
        script=[
            TicketTriage(
                category="refund",
                priority="high",
                language="english",
                order_id="QB-1003",
                summary="Refund review for E-401",
                needs_human=True,
            )
        ]
    )
    result = create_customer_ticket(
        desk,
        model,
        load_customers(),
        "C-101",
        "refund_review",
        "Refund review for order QB-1003, item E-401.",
        order_id="QB-1003",
        chat_summary="Damaged phone",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "damaged"},
        log_path=log_path,
    )
    assert result["ok"] is True
    reopened = TicketDesk(db_path)
    ticket = reopened.get("T-0001")
    assert ticket is not None
    assert ticket["priority"] == "high"
    assert ticket["refund_reason"] == "damaged"
    assert ticket["needs_human"] is True
    assert store.list_refunds() == []
    assert len(reopened.open_tickets()) == 1
    names = [event["event"] for event in read_events(log_path)]
    assert "ticket_created" in names
