"""QuickBasket store: orders, products, refunds and tickets."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from copilot.config import store_today
from copilot.safety import mask_pii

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


def normalize_order_id(text: str) -> str | None:
    """Turn a customer-typed order ID into QB-1001 form, or None."""
    if not isinstance(text, str):
        return None
    match = _ORDER_ID_RE.match(text)
    if not match:
        return None
    return f"QB-{match.group(1)}"


class Store:
    """Holds the given data read-only plus this store's own refunds and tickets."""

    def __init__(self, data_dir: str | Path = "data", today: str | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.today = today if today is not None else store_today()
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

    def get_order(self, order_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    def find_products(self, query: str) -> list[dict[str, Any]]:
        raise NotImplementedError

    def check_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        raise NotImplementedError

    def issue_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        raise NotImplementedError

    def create_ticket(
        self,
        summary: str,
        category: str,
        priority: str,
        order_id: str | None = None,
    ) -> dict[str, Any]:
        raise NotImplementedError

    def list_tickets(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    def list_refunds(self) -> list[dict[str, Any]]:
        raise NotImplementedError
