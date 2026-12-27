"""Order service FastAPI entrypoint (Scenarios 01, 03, 04, 06)."""
from __future__ import annotations

from typing import Dict, List

from fastapi import FastAPI

from shared.schemas import OrderPayload, parse_order, serialize_order
from shared.utils import current_utc_timestamp

app = FastAPI(title="Order Service")
_STATE: Dict[str, object] = {"started": False, "orders": {}}


@app.on_event("startup")
async def on_startup() -> None:
    _STATE["started"] = True
    _STATE["booted_at"] = current_utc_timestamp().isoformat()


@app.on_event("shutdown")
async def on_shutdown() -> None:
    _STATE["started"] = False


@app.post("/orders")
async def create_order(raw_payload: Dict[str, object]) -> Dict[str, object]:
    order: OrderPayload = parse_order(raw_payload)
    serialized = serialize_order(order)
    orders = _STATE["orders"]
    assert isinstance(orders, dict)
    orders[order.order_id] = serialized
    return serialized


@app.get("/orders")
async def list_orders() -> List[Dict[str, object]]:
    orders = _STATE["orders"]
    assert isinstance(orders, dict)
    return list(orders.values())
