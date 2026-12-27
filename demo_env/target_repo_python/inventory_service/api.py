"""Inventory service FastAPI entrypoint (Scenarios 01, 02, 03, 06)."""
from __future__ import annotations

from typing import Dict, Optional

from fastapi import FastAPI
from sqlalchemy.orm import Session

from shared.db import InventoryRecord
from shared.schemas import OrderPayload
from shared.utils import current_utc_timestamp

app = FastAPI(title="Inventory Service")
_SERVICE_STATE: Dict[str, object] = {"ready": False}


@app.on_event("startup")
async def startup_inventory() -> None:
    _SERVICE_STATE["ready"] = True
    _SERVICE_STATE["ready_at"] = current_utc_timestamp().isoformat()


@app.on_event("shutdown")
async def shutdown_inventory() -> None:
    _SERVICE_STATE["ready"] = False


def reserve_for_order(session: Session, order: OrderPayload) -> Dict[str, int]:
    """Reserve line-item quantities using legacy SQLAlchemy 1.4 query calls."""
    reserved: Dict[str, int] = {}
    for item in order.items:
        record: Optional[InventoryRecord] = (
            session.query(InventoryRecord)
            .filter(InventoryRecord.sku == item.sku)
            .first()
        )
        if record is None or record.available_qty < item.quantity:
            raise ValueError(f"Insufficient stock for SKU {item.sku}")
        record.available_qty -= item.quantity
        record.reserved_qty += item.quantity
        reserved[item.sku] = item.quantity
    session.commit()
    return reserved


@app.get("/health")
async def health() -> Dict[str, object]:
    return {"ready": _SERVICE_STATE["ready"]}
