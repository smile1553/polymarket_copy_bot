from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Float, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.analytics import StrategyDiagnostic
    from app.models.execution import ExecutionRequest
    from app.models.paper import PaperOrder, PaperPosition
    from app.models.simulation import SimulatedTrade
    from app.models.trade_signal import TradeSignal
    from app.models.trader import TraderTrade


class Market(Base):
    __tablename__ = "markets"

    id: Mapped[int] = mapped_column(primary_key=True)
    polymarket_market_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    slug: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    question: Mapped[str] = mapped_column(String(500))
    category: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(50), default="active")
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    outcomes: Mapped[list["MarketOutcome"]] = relationship(back_populates="market", cascade="all, delete-orphan")
    trades: Mapped[list["TraderTrade"]] = relationship(back_populates="market")
    signals: Mapped[list["TradeSignal"]] = relationship(back_populates="market")
    simulated_trades: Mapped[list["SimulatedTrade"]] = relationship(back_populates="market")
    paper_orders: Mapped[list["PaperOrder"]] = relationship(back_populates="market")
    paper_positions: Mapped[list["PaperPosition"]] = relationship(back_populates="market")
    strategy_diagnostics: Mapped[list["StrategyDiagnostic"]] = relationship(back_populates="market")
    execution_requests: Mapped[list["ExecutionRequest"]] = relationship(back_populates="market")


class MarketOutcome(Base):
    __tablename__ = "market_outcomes"

    id: Mapped[int] = mapped_column(primary_key=True)
    market_id: Mapped[int] = mapped_column(ForeignKey("markets.id", ondelete="CASCADE"), index=True)
    outcome_name: Mapped[str] = mapped_column(String(255))
    price: Mapped[float | None] = mapped_column(Float)
    probability: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    market: Mapped["Market"] = relationship(back_populates="outcomes")
    simulated_trades: Mapped[list["SimulatedTrade"]] = relationship(back_populates="outcome")
    paper_orders: Mapped[list["PaperOrder"]] = relationship(back_populates="outcome")
    paper_positions: Mapped[list["PaperPosition"]] = relationship(back_populates="outcome")
    execution_requests: Mapped[list["ExecutionRequest"]] = relationship(back_populates="outcome")
