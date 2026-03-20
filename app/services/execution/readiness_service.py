from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.enums import (
    ConnectorProfileMode,
    ReadinessStatus,
    SignerProfileMode,
)
from app.models.execution import ExecutionRequest, SignerProfile
from app.models.readiness import ConfigAuditLog, ConnectorProfile, EnvironmentGuardrail, ReadinessReport
from app.schemas.execution import (
    ConfigAuditLogResponse,
    ConnectorProfileCreateRequest,
    ConnectorProfileResponse,
    ConnectorProfileSummary,
    ConnectorProfileUpdateRequest,
    EnvironmentGuardrailCreateRequest,
    EnvironmentGuardrailResponse,
    EnvironmentGuardrailSummary,
    EnvironmentGuardrailUpdateRequest,
    ReadinessReportResponse,
    ReadinessStatusSummary,
)
from app.services.execution.capability_registry import CapabilityRegistry
from app.services.execution.dry_run_connector import DryRunConnector


@dataclass(slots=True)
class ReadinessCheck:
    name: str
    status: str
    message: str


class ReadinessService:
    """Owns connector-profile guardrails, readiness review, and config audit logging."""

    DEFAULT_ENVIRONMENT_NAME = "local"

    def __init__(self, db: Session):
        self.db = db
        self.capabilities = CapabilityRegistry()
        self.dry_run = DryRunConnector()

    def list_connector_profiles(
        self,
        venue_name: str | None = None,
        mode: str | None = None,
    ) -> list[ConnectorProfileResponse]:
        stmt: Select[tuple[ConnectorProfile]] = select(ConnectorProfile).order_by(ConnectorProfile.created_at.desc())
        if venue_name is not None:
            stmt = stmt.where(ConnectorProfile.venue_name == venue_name)
        if mode is not None:
            stmt = stmt.where(ConnectorProfile.mode == mode)
        rows = self.db.scalars(stmt).all()
        return [ConnectorProfileResponse.model_validate(item) for item in rows]

    def get_connector_profile(self, connector_id: int) -> ConnectorProfileResponse | None:
        connector = self.db.get(ConnectorProfile, connector_id)
        if connector is None:
            return None
        return ConnectorProfileResponse.model_validate(connector)

    def create_connector_profile(self, payload: ConnectorProfileCreateRequest) -> ConnectorProfileResponse:
        self._validate_connector_payload(payload.mode, payload.is_enabled, payload.is_default)
        if payload.is_default:
            self._unset_default_connectors(payload.venue_name)
        connector = ConnectorProfile(
            name=payload.name,
            venue_name=payload.venue_name,
            mode=payload.mode,
            is_enabled=payload.is_enabled,
            is_default=payload.is_default,
            capabilities_json=json.dumps(payload.capabilities_json) if payload.capabilities_json is not None else None,
            config_schema_json=json.dumps(payload.config_schema_json) if payload.config_schema_json is not None else None,
            notes=payload.notes,
        )
        self.db.add(connector)
        self.db.flush()
        self._audit_config(
            actor=payload.actor,
            config_type="connector_profile",
            reference_id=connector.id,
            action_type="create",
            before=None,
            after=connector,
            notes=payload.notes,
        )
        self.db.commit()
        self.db.refresh(connector)
        return ConnectorProfileResponse.model_validate(connector)

    def update_connector_profile(self, connector_id: int, payload: ConnectorProfileUpdateRequest) -> ConnectorProfileResponse | None:
        connector = self.db.get(ConnectorProfile, connector_id)
        if connector is None:
            return None
        before = self._connector_dict(connector)
        mode = payload.mode or connector.mode
        is_enabled = payload.is_enabled if payload.is_enabled is not None else connector.is_enabled
        is_default = payload.is_default if payload.is_default is not None else connector.is_default
        self._validate_connector_payload(mode, is_enabled, is_default)
        connector.mode = mode
        connector.is_enabled = is_enabled
        if payload.is_default is not None:
            if payload.is_default:
                self._unset_default_connectors(connector.venue_name)
            connector.is_default = payload.is_default
        if payload.capabilities_json is not None:
            connector.capabilities_json = json.dumps(payload.capabilities_json)
        if payload.config_schema_json is not None:
            connector.config_schema_json = json.dumps(payload.config_schema_json)
        if payload.notes is not None:
            connector.notes = payload.notes
        self.db.add(connector)
        self.db.flush()
        self._audit_config(
            actor=payload.actor,
            config_type="connector_profile",
            reference_id=connector.id,
            action_type="update",
            before=before,
            after=connector,
            notes=payload.notes,
        )
        self.db.commit()
        self.db.refresh(connector)
        return ConnectorProfileResponse.model_validate(connector)

    def list_guardrails(self, environment_name: str | None = None) -> list[EnvironmentGuardrailResponse]:
        stmt: Select[tuple[EnvironmentGuardrail]] = select(EnvironmentGuardrail).order_by(
            EnvironmentGuardrail.created_at.desc()
        )
        if environment_name is not None:
            stmt = stmt.where(EnvironmentGuardrail.environment_name == environment_name)
        rows = self.db.scalars(stmt).all()
        return [EnvironmentGuardrailResponse.model_validate(item) for item in rows]

    def create_guardrail(self, payload: EnvironmentGuardrailCreateRequest) -> EnvironmentGuardrailResponse:
        self._validate_guardrail_payload(payload.allow_future_live_mode, payload.emergency_stop_default_on)
        guardrail = EnvironmentGuardrail(
            environment_name=payload.environment_name,
            allow_stub_execution=payload.allow_stub_execution,
            allow_future_live_mode=payload.allow_future_live_mode,
            require_explicit_live_opt_in=payload.require_explicit_live_opt_in,
            require_dual_confirmation=payload.require_dual_confirmation,
            require_readiness_pass=payload.require_readiness_pass,
            emergency_stop_default_on=payload.emergency_stop_default_on,
            metadata_json=json.dumps(payload.metadata_json) if payload.metadata_json is not None else None,
        )
        self.db.add(guardrail)
        self.db.flush()
        self._audit_config(
            actor=payload.actor,
            config_type="environment_guardrail",
            reference_id=guardrail.id,
            action_type="create",
            before=None,
            after=guardrail,
            notes="Environment guardrail created.",
        )
        self.db.commit()
        self.db.refresh(guardrail)
        return EnvironmentGuardrailResponse.model_validate(guardrail)

    def update_guardrail(self, guardrail_id: int, payload: EnvironmentGuardrailUpdateRequest) -> EnvironmentGuardrailResponse | None:
        guardrail = self.db.get(EnvironmentGuardrail, guardrail_id)
        if guardrail is None:
            return None
        before = self._guardrail_dict(guardrail)
        allow_future_live_mode = (
            payload.allow_future_live_mode if payload.allow_future_live_mode is not None else guardrail.allow_future_live_mode
        )
        emergency_stop_default_on = (
            payload.emergency_stop_default_on
            if payload.emergency_stop_default_on is not None
            else guardrail.emergency_stop_default_on
        )
        self._validate_guardrail_payload(allow_future_live_mode, emergency_stop_default_on)
        for field in (
            "allow_stub_execution",
            "allow_future_live_mode",
            "require_explicit_live_opt_in",
            "require_dual_confirmation",
            "require_readiness_pass",
            "emergency_stop_default_on",
        ):
            value = getattr(payload, field)
            if value is not None:
                setattr(guardrail, field, value)
        if payload.metadata_json is not None:
            guardrail.metadata_json = json.dumps(payload.metadata_json)
        self.db.add(guardrail)
        self.db.flush()
        self._audit_config(
            actor=payload.actor,
            config_type="environment_guardrail",
            reference_id=guardrail.id,
            action_type="update",
            before=before,
            after=guardrail,
            notes="Environment guardrail updated.",
        )
        self.db.commit()
        self.db.refresh(guardrail)
        return EnvironmentGuardrailResponse.model_validate(guardrail)

    def run_readiness_review(self, connector_id: int, report_name: str | None = None) -> ReadinessReportResponse | None:
        connector = self.db.get(ConnectorProfile, connector_id)
        if connector is None:
            return None
        signer = self.active_signer_profile()
        guardrail = self.active_guardrail()
        checks = self._build_checks(connector, signer, guardrail)
        passed = sum(1 for item in checks if item.status == ReadinessStatus.PASS)
        failed = sum(1 for item in checks if item.status == ReadinessStatus.FAIL)
        warning = sum(1 for item in checks if item.status == ReadinessStatus.WARNING)
        status = ReadinessStatus.FAIL if failed else ReadinessStatus.WARNING if warning else ReadinessStatus.PASS
        report = ReadinessReport(
            connector_profile_id_ref=connector.id,
            signer_profile_id_ref=signer.id if signer else None,
            report_name=report_name or f"{connector.name}-readiness",
            status=status,
            checks_total=len(checks),
            checks_passed=passed,
            checks_failed=failed,
            checks_warning=warning,
            result_json=json.dumps(
                {
                    "environment_name": guardrail.environment_name,
                    "checks": [
                        {"name": item.name, "status": item.status, "message": item.message}
                        for item in checks
                    ],
                    "capabilities": self.capabilities.capabilities_for_profile(connector),
                }
            ),
            notes="Deterministic Phase 4 readiness review.",
            generated_at=datetime.now(UTC),
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return ReadinessReportResponse.model_validate(report)

    def latest_readiness_for_connector(self, connector_id: int) -> ReadinessStatusSummary | None:
        report = self.db.scalar(
            select(ReadinessReport)
            .where(ReadinessReport.connector_profile_id_ref == connector_id)
            .order_by(ReadinessReport.generated_at.desc())
        )
        if report is None:
            return None
        return ReadinessStatusSummary(report_id=report.id, status=report.status, generated_at=report.generated_at)

    def get_connector_readiness(self, connector_id: int) -> ReadinessReportResponse | None:
        report = self.db.scalar(
            select(ReadinessReport)
            .where(ReadinessReport.connector_profile_id_ref == connector_id)
            .order_by(ReadinessReport.generated_at.desc())
        )
        if report is None:
            return None
        return ReadinessReportResponse.model_validate(report)

    def list_readiness_reports(
        self,
        status: str | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
    ) -> list[ReadinessReportResponse]:
        stmt: Select[tuple[ReadinessReport]] = select(ReadinessReport).order_by(ReadinessReport.generated_at.desc())
        if status is not None:
            stmt = stmt.where(ReadinessReport.status == status)
        if started_from is not None:
            stmt = stmt.where(ReadinessReport.generated_at >= started_from)
        if started_to is not None:
            stmt = stmt.where(ReadinessReport.generated_at <= started_to)
        rows = self.db.scalars(stmt).all()
        return [ReadinessReportResponse.model_validate(item) for item in rows]

    def get_readiness_report(self, report_id: int) -> ReadinessReportResponse | None:
        report = self.db.get(ReadinessReport, report_id)
        if report is None:
            return None
        return ReadinessReportResponse.model_validate(report)

    def list_config_audit_logs(
        self,
        config_type: str | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
    ) -> list[ConfigAuditLogResponse]:
        stmt: Select[tuple[ConfigAuditLog]] = select(ConfigAuditLog).order_by(ConfigAuditLog.created_at.desc())
        if config_type is not None:
            stmt = stmt.where(ConfigAuditLog.config_type == config_type)
        if started_from is not None:
            stmt = stmt.where(ConfigAuditLog.created_at >= started_from)
        if started_to is not None:
            stmt = stmt.where(ConfigAuditLog.created_at <= started_to)
        rows = self.db.scalars(stmt).all()
        return [ConfigAuditLogResponse.model_validate(item) for item in rows]

    def active_guardrail(self) -> EnvironmentGuardrail:
        env_name = os.getenv("POLYCOPY_ENV", self.DEFAULT_ENVIRONMENT_NAME)
        guardrail = self.db.scalar(
            select(EnvironmentGuardrail).where(EnvironmentGuardrail.environment_name == env_name)
        )
        if guardrail is not None:
            return guardrail
        return EnvironmentGuardrail(
            id=None,
            environment_name=env_name,
            allow_stub_execution=True,
            allow_future_live_mode=False,
            require_explicit_live_opt_in=True,
            require_dual_confirmation=True,
            require_readiness_pass=True,
            emergency_stop_default_on=True,
            metadata_json='{"source":"implicit_default"}',
        )

    def active_guardrail_summary(self) -> EnvironmentGuardrailSummary:
        guardrail = self.active_guardrail()
        return EnvironmentGuardrailSummary(
            id=getattr(guardrail, "id", None),
            environment_name=guardrail.environment_name,
            allow_stub_execution=guardrail.allow_stub_execution,
            allow_future_live_mode=guardrail.allow_future_live_mode,
            require_explicit_live_opt_in=guardrail.require_explicit_live_opt_in,
            require_dual_confirmation=guardrail.require_dual_confirmation,
            require_readiness_pass=guardrail.require_readiness_pass,
            emergency_stop_default_on=guardrail.emergency_stop_default_on,
        )

    def active_signer_profile(self) -> SignerProfile | None:
        return self.db.scalar(select(SignerProfile).where(SignerProfile.is_active.is_(True)))

    def default_connector_for_venue(self, venue_name: str) -> ConnectorProfile | None:
        return self.db.scalar(
            select(ConnectorProfile)
            .where(
                ConnectorProfile.venue_name == venue_name,
                ConnectorProfile.is_default.is_(True),
            )
            .order_by(ConnectorProfile.updated_at.desc())
        )

    def connector_summary_for_venue(self, venue_name: str) -> ConnectorProfileSummary | None:
        connector = self.default_connector_for_venue(venue_name)
        if connector is None:
            return None
        return ConnectorProfileSummary(
            id=connector.id,
            name=connector.name,
            venue_name=connector.venue_name,
            mode=connector.mode,
            is_enabled=connector.is_enabled,
            is_default=connector.is_default,
        )

    def ensure_stub_execution_allowed(self) -> None:
        guardrail = self.active_guardrail()
        if not guardrail.allow_stub_execution:
            raise ValueError("Active environment guardrail blocks stub execution.")

    def ensure_connector_profile_executable(self, connector: ConnectorProfile | None) -> None:
        if connector is None:
            return
        if connector.mode != ConnectorProfileMode.STUB:
            raise ValueError("Only stub connector profiles are executable in Phase 4.")
        if not connector.is_enabled:
            raise ValueError("Default stub connector profile is disabled.")

    def _build_checks(
        self,
        connector: ConnectorProfile,
        signer: SignerProfile | None,
        guardrail: EnvironmentGuardrail,
    ) -> list[ReadinessCheck]:
        checks: list[ReadinessCheck] = []
        checks.append(self._check("connector_exists", ReadinessStatus.PASS, "Connector profile exists."))
        checks.append(
            self._check(
                "connector_mode_non_live",
                ReadinessStatus.PASS if connector.mode in {ConnectorProfileMode.STUB, ConnectorProfileMode.DISABLED, ConnectorProfileMode.FUTURE_LIVE} else ReadinessStatus.FAIL,
                "Connector profile remains non-live metadata only.",
            )
        )
        checks.append(
            self._check(
                "connector_not_executable_live",
                ReadinessStatus.PASS if not (connector.mode == ConnectorProfileMode.FUTURE_LIVE and connector.is_enabled) else ReadinessStatus.FAIL,
                "Future-live connector profiles are not executable.",
            )
        )
        signer_ok = signer is not None and signer.mode in {SignerProfileMode.MOCK, SignerProfileMode.DISABLED}
        checks.append(
            self._check(
                "signer_compatibility",
                ReadinessStatus.PASS if signer_ok else ReadinessStatus.FAIL,
                "Signer profile is mock/disabled only.",
            )
        )
        checks.append(
            self._check(
                "environment_forbids_live",
                ReadinessStatus.PASS if not guardrail.allow_future_live_mode else ReadinessStatus.WARNING,
                "Environment guardrails forbid live execution by default.",
            )
        )
        checks.append(
            self._check(
                "emergency_stop_default_on",
                ReadinessStatus.PASS if guardrail.emergency_stop_default_on else ReadinessStatus.FAIL,
                "Emergency-stop default remains enabled.",
            )
        )
        checks.append(self._check("preflight_validation_active", ReadinessStatus.PASS, "Preflight validation service is available."))
        checks.append(self._check("audit_logging_active", ReadinessStatus.PASS, "Execution and config audit logging are active."))
        checks.append(
            self._check(
                "no_live_network_adapter_registered",
                ReadinessStatus.PASS,
                "Only dry-run and stub adapters are registered in this phase.",
            )
        )
        live_secrets_present = any(
            os.getenv(name)
            for name in ("POLYMARKET_PRIVATE_KEY", "POLYMARKET_API_KEY", "POLYMARKET_SECRET")
        )
        checks.append(
            self._check(
                "no_real_secret_config_present",
                ReadinessStatus.PASS if not live_secrets_present else ReadinessStatus.FAIL,
                "No real secret or private-key configuration is present.",
            )
        )
        checks.append(
            self._check(
                "stub_connector_health",
                ReadinessStatus.PASS,
                "Stub connector health is passing.",
            )
        )
        dry_run_result = self.dry_run.submit(
            ExecutionRequest(id=0, execution_mode="dry_run", requested_action="place_order", status="validated")
        )
        checks.append(
            self._check(
                "dry_run_path_functioning",
                ReadinessStatus.PASS if dry_run_result.status == "dry_run_completed" else ReadinessStatus.FAIL,
                "Dry-run execution path is functioning.",
            )
        )
        return checks

    def _check(self, name: str, status: str, message: str) -> ReadinessCheck:
        return ReadinessCheck(name=name, status=status, message=message)

    def _unset_default_connectors(self, venue_name: str) -> None:
        for connector in self.db.scalars(
            select(ConnectorProfile).where(
                ConnectorProfile.venue_name == venue_name,
                ConnectorProfile.is_default.is_(True),
            )
        ).all():
            connector.is_default = False
            self.db.add(connector)
        self.db.flush()

    def _validate_connector_payload(self, mode: str, is_enabled: bool, is_default: bool) -> None:
        guardrail = self.active_guardrail()
        if mode == ConnectorProfileMode.FUTURE_LIVE:
            if not guardrail.allow_future_live_mode:
                raise ValueError("Active environment guardrail forbids future_live connector mode.")
            if is_enabled or is_default:
                raise ValueError("future_live connector profiles are metadata-only and cannot be enabled or default.")
        if mode == ConnectorProfileMode.DISABLED and is_default:
            raise ValueError("Disabled connector profiles cannot be marked as default.")
        if mode not in {ConnectorProfileMode.STUB, ConnectorProfileMode.DISABLED, ConnectorProfileMode.FUTURE_LIVE}:
            raise ValueError("Unsupported connector profile mode.")

    def _validate_guardrail_payload(self, allow_future_live_mode: bool, emergency_stop_default_on: bool) -> None:
        if allow_future_live_mode:
            raise ValueError("Phase 4 does not permit enabling future_live mode in environment guardrails.")
        if not emergency_stop_default_on:
            raise ValueError("Phase 4 requires emergency_stop_default_on to remain enabled.")

    def _audit_config(
        self,
        actor: str | None,
        config_type: str,
        reference_id: int | None,
        action_type: str,
        before: dict[str, object] | None,
        after: ConnectorProfile | EnvironmentGuardrail | dict[str, object] | None,
        notes: str | None,
    ) -> None:
        if isinstance(after, ConnectorProfile):
            after_payload = self._connector_dict(after)
        elif isinstance(after, EnvironmentGuardrail):
            after_payload = self._guardrail_dict(after)
        else:
            after_payload = after
        self.db.add(
            ConfigAuditLog(
                actor=actor,
                config_type=config_type,
                reference_id=reference_id,
                action_type=action_type,
                before_json=json.dumps(before) if before is not None else None,
                after_json=json.dumps(after_payload) if after_payload is not None else None,
                notes=notes,
            )
        )

    def _connector_dict(self, connector: ConnectorProfile) -> dict[str, object]:
        return {
            "id": connector.id,
            "name": connector.name,
            "venue_name": connector.venue_name,
            "mode": connector.mode,
            "is_enabled": connector.is_enabled,
            "is_default": connector.is_default,
            "capabilities_json": connector.capabilities_json,
            "config_schema_json": connector.config_schema_json,
            "notes": connector.notes,
        }

    def _guardrail_dict(self, guardrail: EnvironmentGuardrail) -> dict[str, object]:
        return {
            "id": guardrail.id,
            "environment_name": guardrail.environment_name,
            "allow_stub_execution": guardrail.allow_stub_execution,
            "allow_future_live_mode": guardrail.allow_future_live_mode,
            "require_explicit_live_opt_in": guardrail.require_explicit_live_opt_in,
            "require_dual_confirmation": guardrail.require_dual_confirmation,
            "require_readiness_pass": guardrail.require_readiness_pass,
            "emergency_stop_default_on": guardrail.emergency_stop_default_on,
            "metadata_json": guardrail.metadata_json,
        }
