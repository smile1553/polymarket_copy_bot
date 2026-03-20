from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.execution import ExecutionRequest
    from app.models.paper import ApprovalEvent, PaperOrder
    from app.models.simulation import SignalDecision, SimulatedTrade
    from app.models.market import Market
    from app.models.trader import Trader, TraderTrade


class TradeSignal(Base):
    __tablename__ = "trade_signals"

    id: Mapped[int] = mapped_column(primary_key=True)
    trader_id: Mapped[int] = mapped_column(ForeignKey("traders.id", ondelete="SET NULL"), nullable=True, index=True)
    market_id: Mapped[int] = mapped_column(ForeignKey("markets.id", ondelete="SET NULL"), nullable=True, index=True)
    source_trade_id: Mapped[int | None] = mapped_column(
        ForeignKey("trader_trades.id", ondelete="SET NULL"), nullable=True, index=True
    )
    direction: Mapped[str] = mapped_column(String(20))
    confidence: Mapped[float] = mapped_column()
    rationale: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(50), default="pending")
    execution_ready: Mapped[bool] = mapped_column(Boolean, default=False)
    source_trade_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    signal_generated_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    delay_ms: Mapped[int | None] = mapped_column()
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    trader: Mapped["Trader"] = relationship(back_populates="signals")
    market: Mapped["Market"] = relationship(back_populates="signals")
    source_trade: Mapped["TraderTrade"] = relationship()
    simulations: Mapped[list["SimulatedTrade"]] = relationship(back_populates="signal")
    decisions: Mapped[list["SignalDecision"]] = relationship(back_populates="signal", cascade="all, delete-orphan")
    paper_orders: Mapped[list["PaperOrder"]] = relationship(back_populates="signal")
    approval_events: Mapped[list["ApprovalEvent"]] = relationship(
        back_populates="signal",
        cascade="all, delete-orphan",
    )
    execution_requests: Mapped[list["ExecutionRequest"]] = relationship(back_populates="signal")
