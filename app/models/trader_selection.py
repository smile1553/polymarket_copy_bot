from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.trader import Trader


class TraderSelectionProfile(Base):
    __tablename__ = "trader_selection_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    min_score_to_follow: Mapped[float] = mapped_column(Float, default=55.0)
    min_recent_trades: Mapped[int] = mapped_column(Integer, default=3)
    min_win_rate_7d: Mapped[float] = mapped_column(Float, default=0.45)
    min_roi_7d: Mapped[float] = mapped_column(Float, default=0.0)
    max_drawdown_threshold: Mapped[float] = mapped_column(Float, default=0.35)
    max_allowed_staleness_hours: Mapped[int] = mapped_column(Integer, default=72)
    max_active_traders: Mapped[int] = mapped_column(Integer, default=5)
    rotation_cooldown_hours: Mapped[int] = mapped_column(Integer, default=12)
    prefer_shadow_performance: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    states: Mapped[list["TraderSelectionState"]] = relationship(
        back_populates="profile",
        cascade="all, delete-orphan",
    )
    events: Mapped[list["TraderRotationEvent"]] = relationship(
        back_populates="profile",
        cascade="all, delete-orphan",
    )


class TraderSelectionState(Base):
    __tablename__ = "trader_selection_states"
    __table_args__ = (UniqueConstraint("trader_id_ref", "profile_id_ref", name="uq_selection_state_trader_profile"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    trader_id_ref: Mapped[int] = mapped_column(ForeignKey("traders.id", ondelete="CASCADE"), index=True)
    profile_id_ref: Mapped[int] = mapped_column(ForeignKey("trader_selection_profiles.id", ondelete="CASCADE"), index=True)
    state: Mapped[str] = mapped_column(String(32), default="watchlist", index=True)
    score: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    score_components_json: Mapped[str | None] = mapped_column(Text)
    selection_reason: Mapped[str | None] = mapped_column(Text)
    last_evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_state_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    trader: Mapped["Trader"] = relationship()
    profile: Mapped["TraderSelectionProfile"] = relationship(back_populates="states")


class TraderRotationEvent(Base):
    __tablename__ = "trader_rotation_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    trader_id_ref: Mapped[int] = mapped_column(ForeignKey("traders.id", ondelete="CASCADE"), index=True)
    profile_id_ref: Mapped[int] = mapped_column(ForeignKey("trader_selection_profiles.id", ondelete="CASCADE"), index=True)
    previous_state: Mapped[str | None] = mapped_column(String(32), index=True)
    new_state: Mapped[str] = mapped_column(String(32), index=True)
    trigger_type: Mapped[str] = mapped_column(String(64), index=True)
    reason: Mapped[str] = mapped_column(Text)
    details_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    trader: Mapped["Trader"] = relationship()
    profile: Mapped["TraderSelectionProfile"] = relationship(back_populates="events")
