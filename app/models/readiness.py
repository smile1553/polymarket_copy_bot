from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.execution import SignerProfile


class ConnectorProfile(Base):
    __tablename__ = "connector_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    venue_name: Mapped[str] = mapped_column(String(64), index=True)
    mode: Mapped[str] = mapped_column(String(32), index=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    capabilities_json: Mapped[str | None] = mapped_column(Text)
    config_schema_json: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    readiness_reports: Mapped[list["ReadinessReport"]] = relationship(
        back_populates="connector_profile",
        cascade="all, delete-orphan",
    )


class EnvironmentGuardrail(Base):
    __tablename__ = "environment_guardrails"

    id: Mapped[int] = mapped_column(primary_key=True)
    environment_name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    allow_stub_execution: Mapped[bool] = mapped_column(Boolean, default=True)
    allow_future_live_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    require_explicit_live_opt_in: Mapped[bool] = mapped_column(Boolean, default=True)
    require_dual_confirmation: Mapped[bool] = mapped_column(Boolean, default=True)
    require_readiness_pass: Mapped[bool] = mapped_column(Boolean, default=True)
    emergency_stop_default_on: Mapped[bool] = mapped_column(Boolean, default=True)
    metadata_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )


class ReadinessReport(Base):
    __tablename__ = "readiness_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    connector_profile_id_ref: Mapped[int | None] = mapped_column(
        ForeignKey("connector_profiles.id", ondelete="SET NULL"),
        index=True,
    )
    signer_profile_id_ref: Mapped[int | None] = mapped_column(
        ForeignKey("signer_profiles.id", ondelete="SET NULL"),
        index=True,
    )
    report_name: Mapped[str] = mapped_column(String(255), index=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    checks_total: Mapped[int] = mapped_column(Integer)
    checks_passed: Mapped[int] = mapped_column(Integer)
    checks_failed: Mapped[int] = mapped_column(Integer)
    checks_warning: Mapped[int] = mapped_column(Integer)
    result_json: Mapped[str] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    connector_profile: Mapped["ConnectorProfile"] = relationship(back_populates="readiness_reports")
    signer_profile: Mapped["SignerProfile"] = relationship()


class ConfigAuditLog(Base):
    __tablename__ = "config_audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str | None] = mapped_column(String(255), index=True)
    config_type: Mapped[str] = mapped_column(String(64), index=True)
    reference_id: Mapped[int | None] = mapped_column(Integer, index=True)
    action_type: Mapped[str] = mapped_column(String(64), index=True)
    before_json: Mapped[str | None] = mapped_column(Text)
    after_json: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
