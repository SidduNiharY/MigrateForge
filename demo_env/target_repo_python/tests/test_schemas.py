"""Behavioral contract tests for shared Pydantic schemas (Scenario 01 & 06)."""
from __future__ import annotations

import pytest

from shared.schemas import Address, OrderLineItem, OrderPayload, parse_order, serialize_order


def _sample_order_dict() -> dict[str, object]:
    return {
        "order_id": "ORD-1001",
        "customer_email": "Buyer@Example.COM",
        "shipping_address": {
            "street": "123 Market St",
            "city": "San Francisco",
            "postal_code": "94105",
        },
        "items": [
            {"sku": " widget-a ", "quantity": 2, "unit_price_cents": 1500},
        ],
    }


def test_parse_and_serialize_order() -> None:
    order = parse_order(_sample_order_dict())
    assert isinstance(order, OrderPayload)
    assert isinstance(order.shipping_address, Address)
    assert isinstance(order.items[0], OrderLineItem)
    assert order.customer_email == "buyer@example.com"
    assert order.items[0].sku == "WIDGET-A"

    dumped = serialize_order(order)
    assert dumped["order_id"] == "ORD-1001"
    assert dumped["customer_email"] == "buyer@example.com"


def test_rejects_empty_items() -> None:
    raw = _sample_order_dict()
    raw["items"] = []
    with pytest.raises(ValueError, match="line item"):
        parse_order(raw)


def test_rejects_invalid_email() -> None:
    raw = _sample_order_dict()
    raw["customer_email"] = "not-an-email"
    with pytest.raises(ValueError, match="@"):
        parse_order(raw)
