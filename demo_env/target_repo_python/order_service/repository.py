"""Order service repository using SQLAlchemy 1.4 query API (Scenarios 02, 06)."""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy.orm import Session

from shared.db import OrderRecord
from shared.schemas import OrderPayload


class OrderRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_order_id(self, order_id: str) -> Optional[OrderRecord]:
        return (
            self.session.query(OrderRecord)
            .filter(OrderRecord.order_id == order_id)
            .first()
        )

    def list_by_status(self, status: str) -> List[OrderRecord]:
        return (
            self.session.query(OrderRecord)
            .filter_by(status=status)
            .all()
        )

    def create(self, payload: OrderPayload) -> OrderRecord:
        total_cents = sum(
            item.quantity * item.unit_price_cents for item in payload.items
        )
        record = OrderRecord(
            order_id=payload.order_id,
            customer_email=payload.customer_email,
            status="pending",
            total_cents=total_cents,
        )
        self.session.add(record)
        self.session.commit()
        return record
