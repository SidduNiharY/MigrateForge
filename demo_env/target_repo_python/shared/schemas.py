"""Shared domain schemas (Scenarios 01, 04, 05, 06).

Intentionally contains legacy Pydantic V1, datetime.utcnow, and Python 3.10-style
typing constructs for MigrateForge wave-based upgrade demonstrations.
"""
from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional, Union

from pydantic import BaseModel, Field, root_validator, validator


class Address(BaseModel):
    street: str
    city: str
    postal_code: str
    country: str = "US"

    class Config:
        orm_mode = True
        allow_population_by_field_name = True


class OrderLineItem(BaseModel):
    sku: str = Field(..., min_length=2)
    quantity: int = Field(..., gt=0)
    unit_price_cents: int = Field(..., ge=0)

    @validator("sku", pre=True)
    def normalize_sku(cls, value: str) -> str:
        return value.strip().upper()

    class Config:
        orm_mode = True


class OrderPayload(BaseModel):
    """Shared schema referenced by api_gateway, order_service, and inventory_service."""

    order_id: str
    customer_email: str
    shipping_address: Address
    items: List[OrderLineItem]
    notes: Optional[str] = None
    metadata: Dict[str, Union[str, int]] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)

    @validator("customer_email")
    def validate_email(cls, value: str) -> str:
        if "@" not in value:
            raise ValueError("customer_email must contain '@'")
        return value.lower()

    @root_validator
    def ensure_non_empty_items(cls, values: Dict[str, object]) -> Dict[str, object]:
        items = values.get("items")
        if not items:
            raise ValueError("order must include at least one line item")
        return values

    class Config:
        orm_mode = True
        extra = "forbid"


def serialize_order(order: OrderPayload) -> Dict[str, object]:
    """Legacy Pydantic V1 .dict() serialization."""
    return order.dict()


def parse_order(raw: Dict[str, object]) -> OrderPayload:
    """Legacy Pydantic V1 .parse_obj() deserialization."""
    return OrderPayload.parse_obj(raw)
