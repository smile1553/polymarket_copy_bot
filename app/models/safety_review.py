from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ThreatModelEntry(Base):
    __tablename__ = "threat_model_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str] = mapped_column(Text)
    attack_scenario: Mapped[str] = mapped_column(Text)
    impact_level: Mapped[str] = mapped_column(String(20), index=True)
    likelihood_level: Mapped[str] = mapped_column(String(20), index=True)
    mitigation_status: Mapped[str] = mapped_column(String(32), index=True)
    mitigations_json: Mapped[str | None] = mapped_column(Text)
    residual_risk_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )


class DeploymentChecklist(Base):
    __tablename__ = "deployment_checklists"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    environment_name: Mapped[str] = mapped_column(String(100), index=True)
    checklist_type: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    items_total: Mapped[int] = mapped_column(Integer)
    items_passed: Mapped[int] = mapped_column(Integer)
    items_failed: Mapped[int] = mapped_column(Integer)
    items_warning: Mapped[int] = mapped_column(Integer)
    result_json: Mapped[str] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class OperationalRunbook(Base):
    __tablename__ = "operational_runbooks"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    runbook_type: Mapped[str] = mapped_column(String(64), index=True)
    version: Mapped[str] = mapped_column(String(64))
    content_markdown: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )


class SecurityReviewReport(Base):
    __tablename__ = "security_review_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_name: Mapped[str] = mapped_column(String(255), index=True)
    environment_name: Mapped[str] = mapped_column(String(100), index=True)
    overall_status: Mapped[str] = mapped_column(String(20), index=True)
    findings_total: Mapped[int] = mapped_column(Integer)
    findings_critical: Mapped[int] = mapped_column(Integer)
    findings_high: Mapped[int] = mapped_column(Integer)
    findings_medium: Mapped[int] = mapped_column(Integer)
    findings_low: Mapped[int] = mapped_column(Integer)
    report_json: Mapped[str] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
