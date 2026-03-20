from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.execution import ExecutionRequest


class VenueOrder(Base):
    __tablename__ = "venue_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    execution_request_id_ref: Mapped[int | None] = mapped_column(
        ForeignKey("execution_requests.id", ondelete="SET NULL"),
        index=True,
    )
    venue_name: Mapped[str] = mapped_column(String(64), index=True)
    venue_order_id: Mapped[str] = mapped_column(String(255), index=True)
    client_order_id: Mapped[str] = mapped_column(String(255), index=True)
    action_type: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    request_payload_json: Mapped[str | None] = mapped_column(Text)
    response_payload_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    execution_request: Mapped["ExecutionRequest"] = relationship(back_populates="venue_orders")
    events: Mapped[list["VenueOrderEvent"]] = relationship(
        back_populates="venue_order",
        cascade="all, delete-orphan",
        order_by="VenueOrderEvent.created_at.asc()",
    )


class VenueOrderEvent(Base):
    __tablename__ = "venue_order_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    venue_order_id_ref: Mapped[int | None] = mapped_column(
        ForeignKey("venue_orders.id", ondelete="SET NULL"),
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(100), index=True)
    event_message: Mapped[str] = mapped_column(Text)
    metadata_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    venue_order: Mapped["VenueOrder"] = relationship(back_populates="events")
