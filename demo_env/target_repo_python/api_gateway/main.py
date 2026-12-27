"""API Gateway coordinating order_service and inventory_service (Scenarios 03, 05, 06)."""
from __future__ import annotations

from typing import Dict, Union

from fastapi import FastAPI

from inventory_service.api import health as inventory_health
from order_service.api import create_order, list_orders
from shared.schemas import OrderPayload
from shared.utils import build_audit_ticket, current_utc_timestamp

app = FastAPI(title="MigrateForge Demo API Gateway")
_GATEWAY_STATE: Dict[str, Union[str, bool]] = {"online": False}


@app.on_event("startup")
async def gateway_startup() -> None:
    _GATEWAY_STATE["online"] = True
    _GATEWAY_STATE["started_at"] = current_utc_timestamp().isoformat()


@app.on_event("shutdown")
async def gateway_shutdown() -> None:
    _GATEWAY_STATE["online"] = False


@app.post("/gateway/orders")
async def submit_order(order: OrderPayload) -> Dict[str, object]:
    """Top-level Wave 3 consumer importing shared, order_service, and inventory_service."""
    created = await create_order(order.dict())
    audit = build_audit_ticket(
        customer_name="Jane Demo",
        customer_email=order.customer_email,
        customer_ssn="000-00-0000",
        tags=["gateway", "demo"],
    )
    return {
        "order": created,
        "inventory": await inventory_health(),
        "audit_recorded_at": audit["recorded_at"],
    }


@app.get("/gateway/orders")
async def fetch_orders() -> Dict[str, object]:
    return {"orders": await list_orders(), "online": _GATEWAY_STATE["online"]}
