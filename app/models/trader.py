from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.analytics import StrategyDiagnostic
    from app.models.execution import ExecutionRequest
    from app.models.market import Market
    from app.models.paper import PaperOrder
    from app.models.simulation import SimulatedTrade
    from app.models.trade_signal import TradeSignal


class Trader(Base):
    __tablename__ = "traders"

    id: Mapped[int] = mapped_column(primary_key=True)
    wallet_address: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(50), default="active")
    tracking_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str | None] = mapped_column(Text)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    total_volume: Mapped[float] = mapped_column(Float, default=0.0)
    win_rate: Mapped[float] = mapped_column(Float, default=0.0)
    last_trade_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    snapshots: Mapped[list["TraderSnapshot"]] = relationship(back_populates="trader", cascade="all, delete-orphan")
    trades: Mapped[list["TraderTrade"]] = relationship(back_populates="trader", cascade="all, delete-orphan")
    signals: Mapped[list["TradeSignal"]] = relationship(back_populates="trader")
    simulated_trades: Mapped[list["SimulatedTrade"]] = relationship(back_populates="trader")
    paper_orders: Mapped[list["PaperOrder"]] = relationship(back_populates="trader")
    strategy_diagnostics: Mapped[list["StrategyDiagnostic"]] = relationship(back_populates="trader")
    execution_requests: Mapped[list["ExecutionRequest"]] = relationship(back_populates="trader")


class TraderSnapshot(Base):
    __tablename__ = "trader_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    trader_id: Mapped[int] = mapped_column(ForeignKey("traders.id", ondelete="CASCADE"), index=True)
    snapshot_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    realized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    unrealized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    win_rate: Mapped[float] = mapped_column(Float, default=0.0)
    average_position_size: Mapped[float] = mapped_column(Float, default=0.0)
    open_positions: Mapped[int] = mapped_column(Integer, default=0)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    roi_7d: Mapped[float] = mapped_column(Float, default=0.0)
    roi_30d: Mapped[float] = mapped_column(Float, default=0.0)
    win_rate_7d: Mapped[float] = mapped_column(Float, default=0.0)
    win_rate_30d: Mapped[float] = mapped_column(Float, default=0.0)
    recent_trade_count: Mapped[int] = mapped_column(Integer, default=0)
    score_decay_factor: Mapped[float] = mapped_column(Float, default=1.0)
    last_trade_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    trader: Mapped["Trader"] = relationship(back_populates="snapshots")


class TraderTrade(Base):
    __tablename__ = "trader_trades"

    id: Mapped[int] = mapped_column(primary_key=True)
    trader_id: Mapped[int] = mapped_column(ForeignKey("traders.id", ondelete="CASCADE"), index=True)
    market_id: Mapped[int] = mapped_column(ForeignKey("markets.id", ondelete="CASCADE"), index=True)
    side: Mapped[str] = mapped_column(String(20))
    outcome_name: Mapped[str] = mapped_column(String(255))
    quantity: Mapped[float] = mapped_column(Float)
    price: Mapped[float] = mapped_column(Float)
    notional_value: Mapped[float] = mapped_column(Float)
    fee_amount: Mapped[float] = mapped_column(Float, default=0.0)
    realized_pnl: Mapped[float | None] = mapped_column(Float)
    external_trade_id: Mapped[str | None] = mapped_column(String(128), unique=True)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    raw_payload: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    trader: Mapped["Trader"] = relationship(back_populates="trades")
    market: Mapped["Market"] = relationship(back_populates="trades")
    simulated_trades: Mapped[list["SimulatedTrade"]] = relationship(back_populates="source_trade")
