from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from copilot import cli
from copilot import tickets as tickets_module
from copilot.tickets import (
    REPLY_TARGET_HOURS,
    TicketDesk,
    is_overdue,
    reply_due_at,
    reply_target_hours,
    reply_timing,
)

TODAY = "2026-12-21"
NOW_TEXT = "2026-12-21T12:00:00"


def _create_at(
    desk: TicketDesk,
    monkeypatch: pytest.MonkeyPatch,
    ticket_id: str,
    created_at: str,
    **fields: Any,
) -> dict[str, Any]:
    number = ticket_id.split("-", 1)[1]
    customer_id = fields.pop("customer_id", f"C-{number}")
    summary = fields.pop("summary", ticket_id)
    monkeypatch.setattr(tickets_module, "_now", lambda: created_at)
    result = desk.create(customer_id, "not_found", summary, **fields)
    assert result["ticket_id"] == ticket_id
    ticket = desk.get(ticket_id)
    assert ticket is not None
    return ticket


def test_RT1_target_hours_for_each_priority() -> None:
    assert REPLY_TARGET_HOURS == {
        "urgent": 1,
        "high": 4,
        "normal": 24,
        "low": 48,
    }
    assert reply_target_hours("urgent") == 1
    assert reply_target_hours("high") == 4
    assert reply_target_hours("normal") == 24
    assert reply_target_hours("low") == 48
    assert reply_target_hours("critical") is None


def test_RT1_due_at_is_created_time_plus_target() -> None:
    created = datetime(2026, 12, 21, 10, 0, 0)
    for priority, hours in REPLY_TARGET_HOURS.items():
        ticket = {"priority": priority, "created_at": created.isoformat()}
        assert reply_due_at(ticket) == created + timedelta(hours=hours)
    assert reply_due_at({"priority": "low", "created_at": "not a time"}) is None
    assert reply_due_at({"priority": "low", "created_at": None}) is None
    assert reply_due_at({"priority": "critical", "created_at": created.isoformat()}) is None


def test_RT2_overdue_boundary_and_in_progress_with_or_without_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    created = datetime(2026, 12, 21, 10, 0, 0)
    ticket = _create_at(
        desk,
        monkeypatch,
        "T-0001",
        created.isoformat(),
        summary="Normal urgent timing",
        priority="normal",
    )
    due = created + timedelta(hours=24)
    assert is_overdue(ticket, due - timedelta(seconds=1)) is False
    assert is_overdue(ticket, due) is True
    assert is_overdue(ticket, due + timedelta(seconds=1)) is True

    assert desk.set_status("T-0001", "in_progress")["ok"] is True
    in_progress = desk.get("T-0001")
    assert in_progress is not None
    assert is_overdue(in_progress, due + timedelta(hours=1)) is True

    assert desk.reply("T-0001", "We are checking.")["ok"] is True
    assert desk.set_status("T-0001", "in_progress")["ok"] is True
    replied = desk.get("T-0001")
    assert replied is not None
    assert is_overdue(replied, due + timedelta(hours=1)) is False


def test_RT3_waiting_resolved_closed_and_replied_tickets_are_not_overdue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    created = "2026-12-20T00:00:00"
    long_past = datetime(2026, 12, 25, 0, 0, 0)

    _create_at(desk, monkeypatch, "T-0001", created, summary="Waiting no reply")
    assert desk.set_status("T-0001", "waiting_on_customer")["ok"] is True
    waiting = desk.get("T-0001")
    assert waiting is not None
    assert is_overdue(waiting, long_past) is False

    _create_at(desk, monkeypatch, "T-0002", created, summary="Waiting with reply")
    assert desk.reply("T-0002", "Please send a photo.")["ok"] is True
    waited_replied = desk.get("T-0002")
    assert waited_replied is not None
    assert is_overdue(waited_replied, long_past) is False

    _create_at(desk, monkeypatch, "T-0003", created, summary="Resolved")
    assert desk.set_status("T-0003", "resolved")["ok"] is True
    resolved = desk.get("T-0003")
    assert resolved is not None
    assert is_overdue(resolved, long_past) is False

    _create_at(desk, monkeypatch, "T-0004", created, summary="Closed")
    assert desk.set_status("T-0004", "resolved")["ok"] is True
    assert desk.set_status("T-0004", "closed")["ok"] is True
    closed = desk.get("T-0004")
    assert closed is not None
    assert is_overdue(closed, long_past) is False

    _create_at(desk, monkeypatch, "T-0005", created, summary="Replied resolved")
    assert desk.reply("T-0005", "Done.")["ok"] is True
    assert desk.set_status("T-0005", "resolved")["ok"] is True
    replied_resolved = desk.get("T-0005")
    assert replied_resolved is not None
    assert is_overdue(replied_resolved, long_past) is False


def test_RT4_open_tickets_place_overdue_first_and_keep_group_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    reference = datetime(2026, 12, 21, 12, 0, 0)
    _create_at(
        desk,
        monkeypatch,
        "T-0001",
        "2026-12-20T11:00:00",
        summary="Overdue normal",
        priority="normal",
    )
    _create_at(
        desk,
        monkeypatch,
        "T-0002",
        "2026-12-21T11:30:00",
        summary="On-time urgent older",
        priority="urgent",
    )
    _create_at(
        desk,
        monkeypatch,
        "T-0003",
        "2026-12-19T11:00:00",
        summary="Overdue low",
        priority="low",
    )
    _create_at(
        desk,
        monkeypatch,
        "T-0004",
        "2026-12-21T08:00:00",
        summary="Overdue high at deadline",
        priority="high",
    )
    _create_at(
        desk,
        monkeypatch,
        "T-0005",
        "2026-12-21T11:45:00",
        summary="On-time urgent newer",
        priority="urgent",
    )
    _create_at(
        desk,
        monkeypatch,
        "T-0006",
        "2026-12-21T09:00:00",
        summary="On-time normal",
        priority="normal",
    )
    _create_at(
        desk,
        monkeypatch,
        "T-0007",
        "2026-12-20T11:00:00",
        summary="Resolved not listed",
        priority="high",
    )
    assert desk.set_status("T-0007", "resolved")["ok"] is True
    _create_at(
        desk,
        monkeypatch,
        "T-0008",
        "2026-12-21T11:55:00",
        summary="Replied urgent not overdue",
        priority="urgent",
    )
    assert desk.reply("T-0008", "We replied.")["ok"] is True

    ordered = desk.open_tickets(now=reference)
    assert [ticket["ticket_id"] for ticket in ordered] == [
        "T-0004",
        "T-0001",
        "T-0003",
        "T-0002",
        "T-0005",
        "T-0008",
        "T-0006",
    ]
    assert [is_overdue(ticket, reference) for ticket in ordered] == [
        True,
        True,
        True,
        False,
        False,
        False,
        False,
    ]


def test_RT4_on_time_tickets_keep_priority_then_oldest_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    reference = datetime(2026, 12, 21, 12, 0, 0)
    _create_at(
        desk,
        monkeypatch,
        "T-0001",
        "2026-12-21T11:00:00",
        summary="Normal first",
        priority="normal",
    )
    _create_at(
        desk,
        monkeypatch,
        "T-0002",
        "2026-12-21T11:00:00",
        summary="Normal second",
        priority="normal",
    )
    _create_at(
        desk,
        monkeypatch,
        "T-0003",
        "2026-12-21T11:00:00",
        summary="Urgent newer",
        priority="urgent",
    )
    _create_at(
        desk,
        monkeypatch,
        "T-0004",
        "2026-12-21T11:00:00",
        summary="High",
        priority="high",
    )
    ordered = desk.open_tickets(now=reference)
    assert [ticket["ticket_id"] for ticket in ordered] == [
        "T-0003",
        "T-0004",
        "T-0001",
        "T-0002",
    ]


def test_RT5_cli_tickets_show_timing_and_overdue_first(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "desk.db"
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("STORE_TODAY", TODAY)
    desk = TicketDesk(db_path)
    _create_at(
        desk,
        monkeypatch,
        "T-0001",
        "2026-12-21T11:30:00",
        summary="Urgent on time",
        priority="urgent",
    )
    _create_at(
        desk,
        monkeypatch,
        "T-0002",
        "2026-12-20T11:00:00",
        summary="Normal overdue",
        priority="normal",
    )
    _create_at(
        desk,
        monkeypatch,
        "T-0003",
        "2026-12-21T08:00:00",
        summary="High overdue at deadline",
        priority="high",
    )
    monkeypatch.setattr(tickets_module, "_now", lambda: NOW_TEXT)

    assert cli.main(["staff", "tickets"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert [line.split(" | ", 1)[0] for line in lines] == [
        "T-0003",
        "T-0002",
        "T-0001",
    ]
    assert (
        "reply target: 4h | reply due: 2026-12-21T12:00:00 | overdue: yes"
        in lines[0]
    )
    assert (
        "reply target: 24h | reply due: 2026-12-21T11:00:00 | overdue: yes"
        in lines[1]
    )
    assert (
        "reply target: 1h | reply due: 2026-12-21T12:30:00 | overdue: no"
        in lines[2]
    )


def test_RT5_cli_ticket_detail_shows_timing_fields(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "desk.db"
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("STORE_TODAY", TODAY)
    desk = TicketDesk(db_path)
    _create_at(
        desk,
        monkeypatch,
        "T-0001",
        "2026-12-21T08:00:00",
        summary="High overdue",
        priority="high",
        order_id="QB-1001",
    )
    monkeypatch.setattr(tickets_module, "_now", lambda: NOW_TEXT)

    assert cli.main(["staff", "ticket", "T-0001"]) == 0
    shown = capsys.readouterr().out
    for fragment in (
        "ticket_id: T-0001",
        "priority: high",
        "reply_target_hours: 4",
        "reply_due_at: 2026-12-21T12:00:00",
        "overdue: True",
    ):
        assert fragment in shown


def test_RT6_existing_ticket_shapes_and_helpers_are_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = TicketDesk(tmp_path / "tickets.db")
    created = _create_at(
        desk,
        monkeypatch,
        "T-0001",
        "2026-12-21T10:00:00",
        summary="Shape check",
        order_id="QB-1001",
    )
    assert "reply_target_hours" not in created
    assert "reply_due_at" not in created
    assert "overdue" not in created
    assert reply_timing(created, datetime(2026, 12, 21, 10, 0, 0)) == {
        "reply_target_hours": 24,
        "reply_due_at": "2026-12-22T10:00:00",
        "overdue": False,
    }
    assert reply_timing(created, datetime(2026, 12, 22, 10, 0, 0))["overdue"] is True
    assert reply_timing(
        {"priority": "critical", "created_at": "not a time", "status": "open"},
        datetime(2026, 12, 21, 10, 0, 0),
    ) == {
        "reply_target_hours": None,
        "reply_due_at": None,
        "overdue": False,
    }
    assert is_overdue(
        {"priority": "normal", "created_at": "not a time", "status": "open"},
        datetime(2026, 12, 21, 10, 0, 0),
    ) is False


def test_RT6_timezone_offsets_compare_without_errors() -> None:
    busy = datetime(2026, 12, 21, 9, 0, 0, tzinfo=timezone.utc)
    aware_ticket = {
        "priority": "urgent",
        "status": "open",
        "staff_reply": None,
        "created_at": "2026-12-21T08:00:00+00:00",
    }
    assert is_overdue(aware_ticket, busy) is True
    naive_ticket = {
        "priority": "urgent",
        "status": "open",
        "staff_reply": None,
        "created_at": "2026-12-21T08:00:00+00:00",
    }
    assert isinstance(
        is_overdue(naive_ticket, datetime(2026, 12, 21, 9, 0, 0)),
        bool,
    )
