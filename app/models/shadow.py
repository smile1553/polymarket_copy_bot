from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.market import Market
    from app.models.trader import Trader


class ExternalSyncState(Base):
    __tablename__ = "external_sync_state"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_name: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str] = mapped_column(String(64), index=True)
    entity_key: Mapped[str] = mapped_column(String(255), index=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    cursor_json: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )


class VirtualAccount(Base):
    __tablename__ = "virtual_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    base_currency: Mapped[str] = mapped_column(String(16), default="USDC")
    starting_capital: Mapped[float] = mapped_column(Float, default=0.0)
    cash_balance: Mapped[float] = mapped_column(Float, default=0.0)
    reserved_balance: Mapped[float] = mapped_column(Float, default=0.0)
    equity: Mapped[float] = mapped_column(Float, default=0.0)
    realized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    unrealized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    max_drawdown_pct: Mapped[float] = mapped_column(Float, default=0.0)
    daily_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    is_halted: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    halt_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    snapshots: Mapped[list["VirtualAccountSnapshot"]] = relationship(
        back_populates="virtual_account",
        cascade="all, delete-orphan",
    )
    ledger_entries: Mapped[list["VirtualLedgerEntry"]] = relationship(
        back_populates="virtual_account",
        cascade="all, delete-orphan",
    )


class VirtualAccountSnapshot(Base):
    __tablename__ = "virtual_account_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    virtual_account_id_ref: Mapped[int] = mapped_column(ForeignKey("virtual_accounts.id", ondelete="CASCADE"), index=True)
    snapshot_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    cash_balance: Mapped[float] = mapped_column(Float, default=0.0)
    reserved_balance: Mapped[float] = mapped_column(Float, default=0.0)
    equity: Mapped[float] = mapped_column(Float, default=0.0)
    realized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    unrealized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    drawdown_pct: Mapped[float] = mapped_column(Float, default=0.0)
    daily_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    open_positions_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    virtual_account: Mapped["VirtualAccount"] = relationship(back_populates="snapshots")


class VirtualLedgerEntry(Base):
    __tablename__ = "virtual_ledger_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    virtual_account_id_ref: Mapped[int] = mapped_column(ForeignKey("virtual_accounts.id", ondelete="CASCADE"), index=True)
    entry_type: Mapped[str] = mapped_column(String(32), index=True)
    reference_type: Mapped[str | None] = mapped_column(String(64), index=True)
    reference_id: Mapped[int | None] = mapped_column(Integer, index=True)
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    balance_after: Mapped[float] = mapped_column(Float, default=0.0)
    metadata_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    virtual_account: Mapped["VirtualAccount"] = relationship(back_populates="ledger_entries")


class PortfolioConfig(Base):
    __tablename__ = "portfolio_configs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    starting_capital: Mapped[float] = mapped_column(Float, default=0.0)
    max_total_exposure: Mapped[float] = mapped_column(Float, default=0.0)
    max_open_positions: Mapped[int] = mapped_column(Integer, default=0)
    max_exposure_per_market: Mapped[float] = mapped_column(Float, default=0.0)
    max_exposure_per_trader: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )


class RiskConfig(Base):
    __tablename__ = "risk_configs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    daily_loss_limit: Mapped[float] = mapped_column(Float, default=0.0)
    max_drawdown_limit: Mapped[float] = mapped_column(Float, default=0.0)
    max_consecutive_losses: Mapped[int] = mapped_column(Integer, default=0)
    halt_on_security_warning: Mapped[bool] = mapped_column(Boolean, default=True)
    halt_on_readiness_fail: Mapped[bool] = mapped_column(Boolean, default=True)
    halt_on_connector_health_fail: Mapped[bool] = mapped_column(Boolean, default=True)
    auto_stop_on_limit_breach: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )


class CopyTradeConfig(Base):
    __tablename__ = "copytrade_configs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    sizing_mode: Mapped[str] = mapped_column(String(32), default="fixed_amount", index=True)
    fixed_order_amount: Mapped[float | None] = mapped_column(Float)
    portfolio_pct_per_trade: Mapped[float | None] = mapped_column(Float)
    source_position_pct: Mapped[float | None] = mapped_column(Float)
    max_order_amount: Mapped[float | None] = mapped_column(Float)
    min_order_amount: Mapped[float | None] = mapped_column(Float)
    slippage_buffer_pct: Mapped[float] = mapped_column(Float, default=0.0)
    follow_delay_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )


class TraderOverride(Base):
    __tablename__ = "trader_overrides"

    id: Mapped[int] = mapped_column(primary_key=True)
    trader_id_ref: Mapped[int] = mapped_column(ForeignKey("traders.id", ondelete="CASCADE"), index=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    sizing_multiplier: Mapped[float] = mapped_column(Float, default=1.0)
    max_order_amount_override: Mapped[float | None] = mapped_column(Float)
    disable_following: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    trader: Mapped["Trader"] = relationship()


class MarketOverride(Base):
    __tablename__ = "market_overrides"

    id: Mapped[int] = mapped_column(primary_key=True)
    market_id_ref: Mapped[int] = mapped_column(ForeignKey("markets.id", ondelete="CASCADE"), index=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    disable_following: Mapped[bool] = mapped_column(Boolean, default=False)
    max_order_amount_override: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    market: Mapped["Market"] = relationship()
