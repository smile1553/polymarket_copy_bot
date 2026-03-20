from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.market import Market, MarketOutcome
    from app.models.paper import PaperOrder
    from app.models.trade_signal import TradeSignal
    from app.models.trader import Trader
    from app.models.venue import VenueOrder


class ExecutionRequest(Base):
    __tablename__ = "execution_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    signal_id_ref: Mapped[int | None] = mapped_column(ForeignKey("trade_signals.id", ondelete="SET NULL"), index=True)
    paper_order_id_ref: Mapped[int | None] = mapped_column(ForeignKey("paper_orders.id", ondelete="SET NULL"), index=True)
    execution_mode: Mapped[str] = mapped_column(String(32), index=True)
    requested_action: Mapped[str] = mapped_column(String(32), index=True)
    trader_id_ref: Mapped[int | None] = mapped_column(ForeignKey("traders.id", ondelete="SET NULL"), index=True)
    market_id_ref: Mapped[int | None] = mapped_column(ForeignKey("markets.id", ondelete="SET NULL"), index=True)
    outcome_id_ref: Mapped[int | None] = mapped_column(ForeignKey("market_outcomes.id", ondelete="SET NULL"), index=True)
    side: Mapped[str | None] = mapped_column(String(20), index=True)
    requested_price: Mapped[float | None] = mapped_column(Float)
    requested_quantity: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    validation_summary_json: Mapped[str | None] = mapped_column(Text)
    request_payload_json: Mapped[str | None] = mapped_column(Text)
    response_payload_json: Mapped[str | None] = mapped_column(Text)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    signal: Mapped["TradeSignal"] = relationship(back_populates="execution_requests")
    paper_order: Mapped["PaperOrder"] = relationship(back_populates="execution_requests")
    trader: Mapped["Trader"] = relationship(back_populates="execution_requests")
    market: Mapped["Market"] = relationship(back_populates="execution_requests")
    outcome: Mapped["MarketOutcome"] = relationship(back_populates="execution_requests")
    audit_logs: Mapped[list["ExecutionAuditLog"]] = relationship(
        back_populates="execution_request",
        cascade="all, delete-orphan",
    )
    venue_orders: Mapped[list["VenueOrder"]] = relationship(
        back_populates="execution_request",
        cascade="all, delete-orphan",
    )


class ExecutionAuditLog(Base):
    __tablename__ = "execution_audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    execution_request_id_ref: Mapped[int | None] = mapped_column(
        ForeignKey("execution_requests.id", ondelete="SET NULL"),
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(100), index=True)
    event_level: Mapped[str] = mapped_column(String(20), index=True)
    message: Mapped[str] = mapped_column(Text)
    metadata_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    execution_request: Mapped["ExecutionRequest"] = relationship(back_populates="audit_logs")


class SignerProfile(Base):
    __tablename__ = "signer_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    mode: Mapped[str] = mapped_column(String(32), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
