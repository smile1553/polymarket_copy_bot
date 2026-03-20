from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.market import Market, MarketOutcome
    from app.models.trade_signal import TradeSignal
    from app.models.trader import Trader, TraderTrade


class SimulationRun(Base):
    __tablename__ = "simulation_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(String(32), index=True)
    fixed_latency_ms: Mapped[int | None] = mapped_column(Integer)
    default_slippage_bps: Mapped[int] = mapped_column(Integer, default=25)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    config_json: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    simulated_trades: Mapped[list["SimulatedTrade"]] = relationship(
        back_populates="simulation_run",
        cascade="all, delete-orphan",
    )


class SimulatedTrade(Base):
    __tablename__ = "simulated_trades"

    id: Mapped[int] = mapped_column(primary_key=True)
    simulation_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("simulation_runs.id", ondelete="SET NULL"),
        index=True,
    )
    signal_id_ref: Mapped[int | None] = mapped_column(
        ForeignKey("trade_signals.id", ondelete="SET NULL"),
        index=True,
    )
    trader_id_ref: Mapped[int | None] = mapped_column(ForeignKey("traders.id", ondelete="SET NULL"), index=True)
    market_id_ref: Mapped[int | None] = mapped_column(ForeignKey("markets.id", ondelete="SET NULL"), index=True)
    outcome_id_ref: Mapped[int | None] = mapped_column(
        ForeignKey("market_outcomes.id", ondelete="SET NULL"),
        index=True,
    )
    source_trade_id_ref: Mapped[int | None] = mapped_column(
        ForeignKey("trader_trades.id", ondelete="SET NULL"),
        index=True,
    )
    source_trade_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    signal_generated_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    simulated_entry_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    entry_price: Mapped[float | None] = mapped_column(Float)
    source_price: Mapped[float | None] = mapped_column(Float)
    estimated_slippage_pct: Mapped[float | None] = mapped_column(Float)
    quantity: Mapped[float | None] = mapped_column(Float)
    side: Mapped[str | None] = mapped_column(String(20))
    exit_price: Mapped[float | None] = mapped_column(Float)
    pnl: Mapped[float | None] = mapped_column(Float)
    pnl_pct: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    simulation_mode: Mapped[str] = mapped_column(String(32), index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    simulation_run: Mapped["SimulationRun"] = relationship(back_populates="simulated_trades")
    signal: Mapped["TradeSignal"] = relationship(back_populates="simulations")
    trader: Mapped["Trader"] = relationship(back_populates="simulated_trades")
    market: Mapped["Market"] = relationship(back_populates="simulated_trades")
    outcome: Mapped["MarketOutcome"] = relationship(back_populates="simulated_trades")
    source_trade: Mapped["TraderTrade"] = relationship(back_populates="simulated_trades")


class SignalDecision(Base):
    __tablename__ = "signal_decisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    signal_id_ref: Mapped[int | None] = mapped_column(
        ForeignKey("trade_signals.id", ondelete="SET NULL"),
        index=True,
    )
    decision_type: Mapped[str] = mapped_column(String(32), index=True)
    decided_by: Mapped[str | None] = mapped_column(String(255), index=True)
    reason: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    signal: Mapped["TradeSignal"] = relationship(back_populates="decisions")
