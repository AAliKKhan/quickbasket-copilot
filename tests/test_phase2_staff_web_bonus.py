from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from copilot import api as api_module
from copilot import tickets as tickets_module
from copilot.auth import StaffAuth, hash_password
from copilot.store import Store
from copilot.tickets import TicketDesk

TODAY = "2026-12-21"
STAFF_USERNAME = "staff"
STAFF_PASSWORD = "correct-horse-battery-staple"
SESSION_SECRET = "test-session-secret-0123456789abcdef"
ROOT = Path(__file__).resolve().parents[1]


def _staff_auth() -> StaffAuth:
    return StaffAuth(
        accounts={
            STAFF_USERNAME: hash_password(STAFF_PASSWORD, iterations=1_000)
        },
        session_secret=SESSION_SECRET,
    )


def _client(tmp_path: Path) -> tuple[TestClient, TicketDesk, Store]:
    db_path = tmp_path / "quickbasket.db"
    desk = TicketDesk(db_path)
    store = Store(today=TODAY, db_path=db_path)
    app = api_module.create_app(
        store=store,
        desk=desk,
        staff_auth=_staff_auth(),
        log_path=tmp_path / "logs" / "copilot.jsonl",
    )
    return TestClient(app), desk, store


def _login(client: TestClient) -> None:
    response = client.post(
        "/auth/login",
        json={"username": STAFF_USERNAME, "password": STAFF_PASSWORD},
    )
    assert response.status_code == 200


def _create_ticket(
    desk: TicketDesk,
    monkeypatch: pytest.MonkeyPatch,
    created_at: str,
    reason: str = "not_found",
    summary: str = "Parcel is late",
    **fields: Any,
) -> dict[str, Any]:
    monkeypatch.setattr(tickets_module, "_now", lambda: created_at)
    customer_id = fields.pop(
        "customer_id", "C-" + "".join(char for char in created_at if char.isdigit())
    )
    result = desk.create(customer_id, reason, summary, **fields)
    assert result["ok"] is True
    assert result["existing"] is False
    return result


def _refund_ticket(
    desk: TicketDesk, monkeypatch: Any, created_at: str = "2026-12-21T10:00:00"
) -> None:
    _create_ticket(
        desk,
        monkeypatch,
        created_at,
        reason="refund_review",
        summary="Refund review for order QB-1003, item E-401.",
        category="refund",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "damaged"},
    )


def test_SW1_staff_ticket_endpoints_require_staff_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, desk, _ = _client(tmp_path)
    _create_ticket(desk, monkeypatch, "2026-12-21T10:00:00")
    with client:
        responses = [
            client.get("/staff/tickets"),
            client.post("/staff/tickets/T-0001/reply", json={"text": "Hello"}),
            client.post("/staff/tickets/T-0001/approve"),
            client.post("/staff/tickets/T-0001/reject", json={"reason": "No"}),
        ]
    for response in responses:
        assert response.status_code == 401
    assert desk.get("T-0001")["status"] == "open"


def test_SW2_staff_tickets_lists_active_tickets_with_timing(
    tmp_path: Path, monkeypatch: Any
) -> None:
    client, desk, _ = _client(tmp_path)
    _create_ticket(
        desk,
        monkeypatch,
        "2020-01-01T00:00:00",
        summary="Old overdue normal",
        priority="normal",
    )
    _create_ticket(
        desk,
        monkeypatch,
        "2099-01-01T00:00:00",
        summary="Future urgent",
        priority="urgent",
    )
    _create_ticket(
        desk,
        monkeypatch,
        "2020-02-01T00:00:00",
        summary="Resolved ticket",
    )
    monkeypatch.setattr(tickets_module, "_now", lambda: "2020-02-02T00:00:00")
    assert desk.set_status("T-0003", "resolved")["ok"] is True

    with client:
        _login(client)
        response = client.get("/staff/tickets")

    assert response.status_code == 200
    tickets = response.json()
    assert [ticket["ticket_id"] for ticket in tickets] == ["T-0001", "T-0002"]
    assert tickets[0]["summary"] == "Old overdue normal"
    assert tickets[0]["reply_target_hours"] == 24
    assert tickets[0]["reply_due_at"] == "2020-01-02T00:00:00"
    assert tickets[0]["overdue"] is True
    assert tickets[1]["reply_target_hours"] == 1
    assert tickets[1]["reply_due_at"] == "2099-01-01T01:00:00"
    assert tickets[1]["overdue"] is False
    assert "reply_due_at" not in desk.get("T-0001")
    assert desk.get("T-0003")["status"] == "resolved"


def test_SW3_staff_can_reply_and_blank_reply_is_refused(
    tmp_path: Path, monkeypatch: Any
) -> None:
    client, desk, _ = _client(tmp_path)
    _create_ticket(desk, monkeypatch, "2026-12-21T10:00:00")
    _create_ticket(
        desk, monkeypatch, "2026-12-21T10:05:00", summary="Second ticket"
    )
    with client:
        _login(client)
        blank = client.post(
            "/staff/tickets/T-0001/reply", json={"text": "   "}
        )
        first = client.post(
            "/staff/tickets/T-0001/reply", json={"text": "  We are checking.  "}
        )
        blank_second = client.post(
            "/staff/tickets/T-0002/reply", json={"text": ""}
        )
        missing = client.post(
            "/staff/tickets/T-9999/reply", json={"text": "Hello"}
        )

    assert blank.status_code == 400
    assert blank.json()["detail"] == "Reply text is required."
    assert blank_second.status_code == 400
    assert first.status_code == 200
    assert first.json() == {"ok": True}
    stored = desk.get("T-0001")
    assert stored is not None
    assert stored["staff_reply"] == "We are checking."
    assert stored["status"] == "waiting_on_customer"
    assert desk.get("T-0002")["status"] == "open"
    assert desk.get("T-0002")["staff_reply"] is None
    assert missing.status_code == 404


def test_SW4_staff_can_approve_refund_ticket_once(
    tmp_path: Path, monkeypatch: Any
) -> None:
    client, desk, store = _client(tmp_path)
    _refund_ticket(desk, monkeypatch)
    _create_ticket(
        desk,
        monkeypatch,
        "2026-12-21T10:05:00",
        summary="Not a refund",
    )
    with client:
        _login(client)
        approved = client.post("/staff/tickets/T-0001/approve")
        repeated = client.post("/staff/tickets/T-0001/approve")
        ineligible = client.post("/staff/tickets/T-0002/approve")
        missing = client.post("/staff/tickets/T-9999/approve")

    assert approved.status_code == 200
    assert approved.json() == {
        "ok": True,
        "refund_id": "RF-0001",
        "amount": 6500,
    }
    assert desk.get("T-0001")["status"] == "resolved"
    assert len(store.list_refunds()) == 1
    assert repeated.status_code == 400
    assert ineligible.status_code == 400
    assert desk.get("T-0002")["status"] == "open"
    assert missing.status_code == 404
    assert store.list_refunds()[0]["refund_id"] == "RF-0001"


def test_SW5_staff_can_reject_refund_ticket_with_reason_only(
    tmp_path: Path, monkeypatch: Any
) -> None:
    client, desk, store = _client(tmp_path)
    _refund_ticket(desk, monkeypatch, "2026-12-21T10:00:00")
    _refund_ticket(desk, monkeypatch, "2026-12-21T10:05:00")
    with client:
        _login(client)
        blank = client.post(
            "/staff/tickets/T-0001/reject", json={"reason": "   "}
        )
        rejected = client.post(
            "/staff/tickets/T-0001/reject",
            json={"reason": "  Damage not confirmed  "},
        )
        missing = client.post(
            "/staff/tickets/T-9999/reject", json={"reason": "No"}
        )

    assert blank.status_code == 400
    assert blank.json()["detail"] == "A rejection reason is required."
    assert rejected.status_code == 200
    assert rejected.json() == {"ok": True}
    stored = desk.get("T-0001")
    assert stored is not None
    assert stored["status"] == "resolved"
    assert stored["staff_reply"] == "Refund rejected: Damage not confirmed"
    assert desk.get("T-0002")["status"] == "open"
    assert missing.status_code == 404
    assert store.list_refunds() == []


def test_SW6_staff_web_has_customer_ticket_panel_and_safe_actions() -> None:
    html = (ROOT / "templates" / "staff.html").read_text(encoding="utf-8")
    script = (ROOT / "frontend" / "staff.js").read_text(encoding="utf-8")
    styles = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")

    assert 'id="customer-tickets-list"' in html
    assert "Customer tickets" in html
    for marker in (
        'fetch("/staff/tickets"',
        'fetch("/staff/tickets/"',
        '"/reply"',
        '"/approve"',
        '"/reject"',
        "replyToTicket",
        "decideTicketRefund",
        "deskBusyTickets",
        "replyDrafts",
        "rejectDrafts",
        "waiting_on_customer",
        "textContent",
        "createElement",
        "replaceChildren",
    ):
        assert marker in script, marker
    for forbidden in (
        "innerHTML",
        "outerHTML",
        "insertAdjacentHTML",
        "document.write",
        "eval(",
        "new Function",
    ):
        assert forbidden not in script, forbidden
    assert ".ticket-work-card" in styles
