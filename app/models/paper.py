from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Float, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.execution import ExecutionRequest
    from app.models.market import Market, MarketOutcome
    from app.models.trade_signal import TradeSignal
    from app.models.trader import Trader


class PaperOrder(Base):
    __tablename__ = "paper_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    signal_id_ref: Mapped[int | None] = mapped_column(ForeignKey("trade_signals.id", ondelete="SET NULL"), index=True)
    trader_id_ref: Mapped[int | None] = mapped_column(ForeignKey("traders.id", ondelete="SET NULL"), index=True)
    market_id_ref: Mapped[int | None] = mapped_column(ForeignKey("markets.id", ondelete="SET NULL"), index=True)
    outcome_id_ref: Mapped[int | None] = mapped_column(
        ForeignKey("market_outcomes.id", ondelete="SET NULL"),
        index=True,
    )
    side: Mapped[str] = mapped_column(String(20), index=True)
    requested_price: Mapped[float | None] = mapped_column(Float)
    requested_quantity: Mapped[float | None] = mapped_column(Float)
    effective_price: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    execution_mode: Mapped[str] = mapped_column(String(20), default="paper", index=True)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    signal: Mapped["TradeSignal"] = relationship(back_populates="paper_orders")
    trader: Mapped["Trader"] = relationship(back_populates="paper_orders")
    market: Mapped["Market"] = relationship(back_populates="paper_orders")
    outcome: Mapped["MarketOutcome"] = relationship(back_populates="paper_orders")
    fills: Mapped[list["PaperFill"]] = relationship(back_populates="paper_order", cascade="all, delete-orphan")
    execution_requests: Mapped[list["ExecutionRequest"]] = relationship(back_populates="paper_order")


class PaperFill(Base):
    __tablename__ = "paper_fills"

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_order_id_ref: Mapped[int | None] = mapped_column(ForeignKey("paper_orders.id", ondelete="SET NULL"), index=True)
    fill_price: Mapped[float] = mapped_column(Float)
    fill_quantity: Mapped[float] = mapped_column(Float)
    fee: Mapped[float] = mapped_column(Float, default=0.0)
    fill_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    paper_order: Mapped["PaperOrder"] = relationship(back_populates="fills")


class PaperPosition(Base):
    __tablename__ = "paper_positions"

    id: Mapped[int] = mapped_column(primary_key=True)
    market_id_ref: Mapped[int | None] = mapped_column(ForeignKey("markets.id", ondelete="SET NULL"), index=True)
    outcome_id_ref: Mapped[int | None] = mapped_column(
        ForeignKey("market_outcomes.id", ondelete="SET NULL"),
        index=True,
    )
    side: Mapped[str] = mapped_column(String(20), index=True)
    quantity: Mapped[float] = mapped_column(Float, default=0.0)
    avg_entry_price: Mapped[float] = mapped_column(Float, default=0.0)
    realized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    unrealized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    market: Mapped["Market"] = relationship(back_populates="paper_positions")
    outcome: Mapped["MarketOutcome"] = relationship(back_populates="paper_positions")


class ApprovalEvent(Base):
    __tablename__ = "approval_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    signal_id_ref: Mapped[int | None] = mapped_column(ForeignKey("trade_signals.id", ondelete="SET NULL"), index=True)
    decision_type: Mapped[str] = mapped_column(String(32), index=True)
    actor: Mapped[str | None] = mapped_column(String(255), index=True)
    reason: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    signal: Mapped["TradeSignal"] = relationship(back_populates="approval_events")
