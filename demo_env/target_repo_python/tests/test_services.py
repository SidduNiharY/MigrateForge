"""Behavioral tests for order/inventory repositories and FastAPI services (Scenarios 02, 03, 06)."""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from inventory_service.api import reserve_for_order
from order_service.api import app as order_app
from order_service.repository import OrderRepository
from shared.db import Base, InventoryRecord
from shared.schemas import parse_order


def _make_session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_order_repository_crud() -> None:
    session = _make_session()
    repo = OrderRepository(session)
    payload = parse_order(
        {
            "order_id": "ORD-2002",
            "customer_email": "alice@example.com",
            "shipping_address": {
                "street": "10 Main St",
                "city": "Seattle",
                "postal_code": "98101",
            },
            "items": [{"sku": "bk-1", "quantity": 3, "unit_price_cents": 1000}],
        }
    )
    created = repo.create(payload)
    assert created.total_cents == 3000

    fetched = repo.get_by_order_id("ORD-2002")
    assert fetched is not None
    assert fetched.customer_email == "alice@example.com"
    assert len(repo.list_by_status("pending")) == 1


def test_inventory_reservation() -> None:
    session = _make_session()
    session.add(InventoryRecord(sku="SKU-9", available_qty=5, reserved_qty=0))
    session.commit()

    payload = parse_order(
        {
            "order_id": "ORD-3003",
            "customer_email": "bob@example.com",
            "shipping_address": {
                "street": "50 Oak Ave",
                "city": "Austin",
                "postal_code": "78701",
            },
            "items": [{"sku": "sku-9", "quantity": 2, "unit_price_cents": 500}],
        }
    )
    reserved = reserve_for_order(session, payload)
    assert reserved == {"SKU-9": 2}


def test_order_service_api_roundtrip() -> None:
    with TestClient(order_app) as client:
        resp = client.post(
            "/orders",
            json={
                "order_id": "ORD-4004",
                "customer_email": "carol@example.com",
                "shipping_address": {
                    "street": "77 Pine Rd",
                    "city": "Boston",
                    "postal_code": "02108",
                },
                "items": [{"sku": "pen-2", "quantity": 1, "unit_price_cents": 300}],
            },
        )
        assert resp.status_code == 200
        assert resp.json()["order_id"] == "ORD-4004"

        listed = client.get("/orders")
        assert listed.status_code == 200
        assert any(o["order_id"] == "ORD-4004" for o in listed.json())
