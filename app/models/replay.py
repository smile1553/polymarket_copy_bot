from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ReplayRun(Base):
    __tablename__ = "replay_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    from_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    to_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    tracked_wallets_json: Mapped[str | None] = mapped_column(Text)
    profile_config_json: Mapped[str | None] = mapped_column(Text)
    result_summary_json: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    events: Mapped[list["ReplayEvent"]] = relationship(back_populates="replay_run", cascade="all, delete-orphan")
    results: Mapped[list["ReplayResult"]] = relationship(back_populates="replay_run", cascade="all, delete-orphan")


class ReplayEvent(Base):
    __tablename__ = "replay_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    replay_run_id_ref: Mapped[int] = mapped_column(ForeignKey("replay_runs.id", ondelete="CASCADE"), index=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    source_type: Mapped[str] = mapped_column(String(64), index=True)
    source_id: Mapped[int | None] = mapped_column(Integer, index=True)
    payload_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    replay_run: Mapped["ReplayRun"] = relationship(back_populates="events")


class ReplayResult(Base):
    __tablename__ = "replay_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    replay_run_id_ref: Mapped[int] = mapped_column(ForeignKey("replay_runs.id", ondelete="CASCADE"), index=True)
    final_equity: Mapped[float] = mapped_column(Float, default=0.0)
    realized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    unrealized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    max_drawdown_pct: Mapped[float] = mapped_column(Float, default=0.0)
    total_followed_trades: Mapped[int] = mapped_column(Integer, default=0)
    total_skipped_trades: Mapped[int] = mapped_column(Integer, default=0)
    total_rejected_by_risk: Mapped[int] = mapped_column(Integer, default=0)
    total_rotation_events: Mapped[int] = mapped_column(Integer, default=0)
    halt_triggered: Mapped[bool] = mapped_column(default=False)
    halt_reason: Mapped[str | None] = mapped_column(Text)
    result_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    replay_run: Mapped["ReplayRun"] = relationship(back_populates="results")
