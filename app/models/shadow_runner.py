from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ShadowRunnerState(Base):
    __tablename__ = "shadow_runner_states"

    id: Mapped[int] = mapped_column(primary_key=True)
    runner_name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="idle", index=True)
    last_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_completed_cycle_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    current_cycle_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_error_message: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    cycles: Mapped[list["ShadowRunnerCycle"]] = relationship(back_populates="runner_state", cascade="all, delete-orphan")
    events: Mapped[list["ShadowRunnerEvent"]] = relationship(back_populates="runner_state", cascade="all, delete-orphan")


class ShadowRunnerCycle(Base):
    __tablename__ = "shadow_runner_cycles"

    id: Mapped[int] = mapped_column(primary_key=True)
    runner_state_id_ref: Mapped[int] = mapped_column(ForeignKey("shadow_runner_states.id", ondelete="CASCADE"), index=True)
    cycle_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    cycle_finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(32), default="running", index=True)
    ingestion_summary_json: Mapped[str | None] = mapped_column(Text)
    selection_summary_json: Mapped[str | None] = mapped_column(Text)
    shadow_summary_json: Mapped[str | None] = mapped_column(Text)
    notification_summary_json: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    runner_state: Mapped["ShadowRunnerState"] = relationship(back_populates="cycles")


class ShadowRunnerEvent(Base):
    __tablename__ = "shadow_runner_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    runner_state_id_ref: Mapped[int] = mapped_column(ForeignKey("shadow_runner_states.id", ondelete="CASCADE"), index=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    severity: Mapped[str] = mapped_column(String(32), index=True)
    message: Mapped[str] = mapped_column(Text)
    payload_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    runner_state: Mapped["ShadowRunnerState"] = relationship(back_populates="events")
