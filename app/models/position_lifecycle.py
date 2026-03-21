from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ExitPolicyConfig(Base):
    __tablename__ = "exit_policy_configs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    legacy_exit_mode: Mapped[str] = mapped_column(String(64), default="hold_until_resolution", index=True)
    timed_exit_hours: Mapped[int | None] = mapped_column(Integer)
    profit_take_pct: Mapped[float | None] = mapped_column(default=None)
    stop_loss_pct: Mapped[float | None] = mapped_column(default=None)
    max_legacy_positions: Mapped[int] = mapped_column(Integer, default=0)
    force_close_on_rotation: Mapped[bool] = mapped_column(Boolean, default=False)
    force_close_on_halt: Mapped[bool] = mapped_column(Boolean, default=True)
    force_close_on_market_disable: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )


class PositionLifecycleState(Base):
    __tablename__ = "position_lifecycle_states"
    __table_args__ = (UniqueConstraint("paper_position_id_ref", name="uq_position_lifecycle_position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_position_id_ref: Mapped[int] = mapped_column(ForeignKey("paper_positions.id", ondelete="CASCADE"), index=True)
    lifecycle_state: Mapped[str] = mapped_column(String(32), default="active_follow", index=True)
    source_trader_id_ref: Mapped[int | None] = mapped_column(ForeignKey("traders.id", ondelete="SET NULL"), index=True)
    selection_state_at_open: Mapped[str | None] = mapped_column(String(32), index=True)
    became_legacy_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    close_policy_reason: Mapped[str | None] = mapped_column(Text)
    managed_by_exit_policy: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    paper_position = relationship("PaperPosition")
    source_trader = relationship("Trader")


class PositionExitEvent(Base):
    __tablename__ = "position_exit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_position_id_ref: Mapped[int] = mapped_column(ForeignKey("paper_positions.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    reason: Mapped[str] = mapped_column(Text)
    details_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    paper_position = relationship("PaperPosition")
