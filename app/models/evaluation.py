from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class EvaluationReport(Base):
    __tablename__ = "evaluation_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    report_type: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default="completed", index=True)
    from_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    to_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    subject_type: Mapped[str | None] = mapped_column(String(64), index=True)
    subject_ids_json: Mapped[str | None] = mapped_column(Text)
    summary_json: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    metrics: Mapped[list["EvaluationMetric"]] = relationship(
        back_populates="evaluation_report",
        cascade="all, delete-orphan",
    )


class EvaluationMetric(Base):
    __tablename__ = "evaluation_metrics"

    id: Mapped[int] = mapped_column(primary_key=True)
    evaluation_report_id_ref: Mapped[int] = mapped_column(
        ForeignKey("evaluation_reports.id", ondelete="CASCADE"),
        index=True,
    )
    metric_name: Mapped[str] = mapped_column(String(128), index=True)
    metric_value: Mapped[float] = mapped_column(default=0.0)
    metric_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    evaluation_report: Mapped["EvaluationReport"] = relationship(back_populates="metrics")


class ConfigComparisonRun(Base):
    __tablename__ = "config_comparison_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    baseline_config_json: Mapped[str] = mapped_column(Text)
    candidate_config_json: Mapped[str] = mapped_column(Text)
    replay_run_ids_json: Mapped[str | None] = mapped_column(Text)
    comparison_summary_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )
