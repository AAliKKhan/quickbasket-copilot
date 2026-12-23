"""QuickBasket store: orders, products, refunds and tickets."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
from datetime import date
from pathlib import Path
from typing import Any

from copilot.config import store_today
from copilot.safety import mask_pii

DEFAULT_DB_PATH = "db/quickbasket.db"


def configured_db_path() -> str:
    """Return a writable SQLite database path for local or Vercel runtime."""
    path = os.getenv("DB_PATH", DEFAULT_DB_PATH).strip() or DEFAULT_DB_PATH
    if not os.environ.get("VERCEL") or path == ":memory:":
        return path
    if path.startswith("/tmp/"):
        return path
    return f"/tmp/{Path(path).name or 'quickbasket.db'}"


def _connect_database(db_path: str) -> sqlite3.Connection:
    if db_path != ":memory:":
        Path(db_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    return connection


def _number_after_prefix(identifier: str, prefix: str) -> int:
    try:
        return int(str(identifier).split(prefix, 1)[1])
    except (IndexError, ValueError):
        return 0

_ORDER_ID_RE = re.compile(r"^\s*#?\s*[Qq][Bb][\s\-]?(\d{4})\s*$")

_TICKET_CATEGORIES = (
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
)
_TICKET_PRIORITIES = ("low", "normal", "high", "urgent")

_REFUND_REASONS = (
    "damaged",
    "wrong_item",
    "missing",
    "expired",
    "not_working",
    "changed_mind",
)
_ALL_CATEGORIES = frozenset({"fresh", "grocery", "household", "electronics"})
_REASON_CATEGORIES: dict[str, frozenset[str]] = {
    "damaged": _ALL_CATEGORIES,
    "wrong_item": _ALL_CATEGORIES,
    "missing": _ALL_CATEGORIES,
    "expired": frozenset({"fresh", "grocery"}),
    "not_working": frozenset({"electronics"}),
    "changed_mind": frozenset({"grocery", "household", "electronics"}),
}
_REFUND_DAYS = {"fresh": 1, "grocery": 7, "household": 7, "electronics": 7}
_CHANGED_MIND_ELECTRONICS_DAYS = 3


def _refused(message: str) -> dict[str, Any]:
    return {"eligible": False, "amount": 0, "message": message}


def _refund_days(category: str, reason_key: str) -> int:
    if category == "electronics" and reason_key == "changed_mind":
        return _CHANGED_MIND_ELECTRONICS_DAYS
    return _REFUND_DAYS.get(category, 7)


def _normalize_reason(raw: str) -> str:
    if not isinstance(raw, str):
        return ""
    return re.sub(r"[\s_\-]+", "_", raw.strip().lower())


def _as_date(value: str | date) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value).strip())


def normalize_order_id(text: str) -> str | None:
    """Turn a customer-typed order ID into QB-1001 form, or None."""
    if not isinstance(text, str):
        return None
    match = _ORDER_ID_RE.match(text)
    if not match:
        return None
    return f"QB-{match.group(1)}"


def _mask_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) <= 6:
        return "*" * len(digits)
    return f"{digits[:4]}-{'*' * (len(digits) - 6)}{digits[-2:]}"


class Store:
    """Holds the given data read-only plus this store's own refunds and tickets."""

    def __init__(
        self,
        data_dir: str | Path = "data",
        today: str | None = None,
        db_path: str | Path | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.today = today if today is not None else store_today()
        self.db_path = str(db_path) if db_path is not None else None
        with (self.data_dir / "orders.json").open(encoding="utf-8") as handle:
            orders_data = json.load(handle)
        with (self.data_dir / "products.json").open(encoding="utf-8") as handle:
            products_data = json.load(handle)
        self._orders: dict[str, dict[str, Any]] = {
            order["order_id"]: order for order in orders_data
        }
        self._products: list[dict[str, Any]] = list(products_data)
        self._products_by_sku: dict[str, dict[str, Any]] = {
            product["sku"].upper(): product for product in self._products
        }
        self._refunds: list[dict[str, Any]] = []
        self._tickets: list[dict[str, Any]] = []
        self._next_refund = 1
        self._next_ticket = 1
        self._lock = threading.RLock()
        self._db: sqlite3.Connection | None = None
        if self.db_path is not None:
            self._db = _connect_database(self.db_path)
            self._create_tables()
            self._load_saved()

    def _create_tables(self) -> None:
        if self._db is None:
            return
        with self._db:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS store_refunds ("
                "seq INTEGER PRIMARY KEY AUTOINCREMENT, "
                "refund_id TEXT NOT NULL UNIQUE, "
                "order_id TEXT NOT NULL, sku TEXT NOT NULL, "
                "reason TEXT NOT NULL, amount INTEGER NOT NULL)"
            )
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS store_tickets ("
                "seq INTEGER PRIMARY KEY AUTOINCREMENT, "
                "ticket_id TEXT NOT NULL UNIQUE, summary TEXT NOT NULL, "
                "category TEXT NOT NULL, priority TEXT NOT NULL, order_id TEXT)"
            )

    def _load_saved(self) -> None:
        if self._db is None:
            return
        refund_rows = self._db.execute(
            "SELECT refund_id, order_id, sku, reason, amount "
            "FROM store_refunds ORDER BY seq"
        ).fetchall()
        self._refunds = [dict(row) for row in refund_rows]
        if self._refunds:
            self._next_refund = (
                max(
                    _number_after_prefix(refund["refund_id"], "RF-")
                    for refund in self._refunds
                )
                + 1
            )
        ticket_rows = self._db.execute(
            "SELECT ticket_id, summary, category, priority, order_id "
            "FROM store_tickets ORDER BY seq"
        ).fetchall()
        self._tickets = [dict(row) for row in ticket_rows]
        if self._tickets:
            self._next_ticket = (
                max(
                    _number_after_prefix(ticket["ticket_id"], "T-")
                    for ticket in self._tickets
                )
                + 1
            )

    def get_order(self, order_id: str) -> dict[str, Any] | None:
        normalized = normalize_order_id(order_id)
        if normalized is None:
            return None
        order = self._orders.get(normalized)
        if order is None:
            return None
        items: list[dict[str, Any]] = []
        for item in order["items"]:
            product = self._products_by_sku.get(str(item["sku"]).upper(), {})
            quantity = item["qty"]
            price = item["price"]
            items.append(
                {
                    "sku": item["sku"],
                    "name": product.get("name", item["sku"]),
                    "category": product.get("category", "unknown"),
                    "qty": quantity,
                    "price": price,
                    "line_total": quantity * price,
                }
            )
        return {
            "order_id": order["order_id"],
            "customer_name": order["customer_name"],
            "phone": _mask_phone(order["phone"]),
            "area": order["area"],
            "note": mask_pii(order.get("note") or ""),
            "status": order["status"],
            "placed_on": order["placed_on"],
            "delivered_on": order["delivered_on"],
            "items": items,
            "delivery_fee": order["delivery_fee"],
            "total": order["total"],
        }

    def find_products(self, query: str) -> list[dict[str, Any]]:
        if not isinstance(query, str):
            return []
        needle = query.strip().lower()
        if not needle:
            return []
        results: list[dict[str, Any]] = []
        for product in self._products:
            if needle in product["name"].lower() or needle in product["sku"].lower():
                results.append(
                    {
                        "sku": product["sku"],
                        "name": product["name"],
                        "category": product["category"],
                        "price": product["price"],
                        "in_stock": product["in_stock"],
                    }
                )
                if len(results) == 5:
                    break
        return results

    def check_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        normalized = normalize_order_id(order_id)
        order = self._orders.get(normalized) if normalized else None
        if order is None:
            return _refused(f"Order '{order_id}' was not found.")
        if order["status"] != "delivered":
            return _refused(
                f"Order {order['order_id']} has status '{order['status']}'; "
                "only delivered orders can be refunded."
            )
        sku_key = (sku or "").strip().upper() if isinstance(sku, str) else ""
        item = next(
            (line for line in order["items"] if str(line["sku"]).upper() == sku_key),
            None,
        )
        if item is None:
            return _refused(f"Item {sku} is not in order {order['order_id']}.")
        product = self._products_by_sku.get(sku_key, {})
        category = product.get("category", "unknown")
        reason_key = _normalize_reason(reason)
        if reason_key not in _REFUND_REASONS:
            return _refused(
                f"Reason '{reason}' is not valid. Valid reasons: "
                + ", ".join(_REFUND_REASONS)
                + "."
            )
        if category not in _REASON_CATEGORIES[reason_key]:
            return _refused(
                f"Reason '{reason_key}' is not accepted for {category} items."
            )
        today = _as_date(self.today)
        delivered_on = date.fromisoformat(order["delivered_on"])
        days = (today - delivered_on).days
        limit = _refund_days(category, reason_key)
        if days > limit:
            unit = "day" if limit == 1 else "days"
            return _refused(
                f"The refund window for {category} items is {limit} {unit}; "
                f"this item was delivered on {order['delivered_on']} ({days} days ago)."
            )
        if any(
            refund["order_id"] == order["order_id"]
            and str(refund["sku"]).upper() == sku_key
            for refund in self._refunds
        ):
            return _refused(
                f"Item {item['sku']} in order {order['order_id']} "
                "has already been refunded."
            )
        amount = item["qty"] * item["price"]
        return {
            "eligible": True,
            "amount": amount,
            "message": (
                f"Refund of {amount} is allowed for {item['sku']} "
                f"in order {order['order_id']} ({reason_key})."
            ),
        }

    def issue_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        with self._lock:
            check = self.check_refund(order_id, sku, reason)
            if not check["eligible"]:
                return {"ok": False, "error": check["message"]}
            refund = {
                "refund_id": f"RF-{self._next_refund:04d}",
                "order_id": normalize_order_id(order_id),
                "sku": sku.strip().upper(),
                "reason": _normalize_reason(reason),
                "amount": check["amount"],
            }
            if self._db is not None:
                with self._db:
                    self._db.execute(
                        "INSERT INTO store_refunds "
                        "(refund_id, order_id, sku, reason, amount) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (
                            refund["refund_id"],
                            refund["order_id"],
                            refund["sku"],
                            refund["reason"],
                            refund["amount"],
                        ),
                    )
            self._refunds.append(refund)
            self._next_refund += 1
            return {
                "ok": True,
                "refund_id": refund["refund_id"],
                "amount": refund["amount"],
            }

    def create_ticket(
        self,
        summary: str,
        category: str,
        priority: str,
        order_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            text = summary.strip() if isinstance(summary, str) else ""
            if not 1 <= len(text) <= 200:
                return {
                    "ok": False,
                    "error": "Ticket summary must be 1 to 200 characters.",
                }
            if category not in _TICKET_CATEGORIES:
                return {
                    "ok": False,
                    "error": "Category must be one of: "
                    + ", ".join(_TICKET_CATEGORIES)
                    + ".",
                }
            if priority not in _TICKET_PRIORITIES:
                return {
                    "ok": False,
                    "error": "Priority must be one of: "
                    + ", ".join(_TICKET_PRIORITIES)
                    + ".",
                }
            linked_order: str | None = None
            if order_id is not None and str(order_id).strip() != "":
                linked_order = normalize_order_id(order_id)
                if linked_order is None or linked_order not in self._orders:
                    return {"ok": False, "error": f"Order '{order_id}' was not found."}
            ticket = {
                "ticket_id": f"T-{self._next_ticket:04d}",
                "summary": text,
                "category": category,
                "priority": priority,
                "order_id": linked_order,
            }
            if self._db is not None:
                with self._db:
                    self._db.execute(
                        "INSERT INTO store_tickets "
                        "(ticket_id, summary, category, priority, order_id) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (
                            ticket["ticket_id"],
                            ticket["summary"],
                            ticket["category"],
                            ticket["priority"],
                            ticket["order_id"],
                        ),
                    )
            self._tickets.append(ticket)
            self._next_ticket += 1
            return {"ok": True, "ticket_id": ticket["ticket_id"]}

    def list_tickets(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(ticket) for ticket in self._tickets]

    def list_refunds(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(refund) for refund in self._refunds]
