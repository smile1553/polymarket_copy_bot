from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.enums import (
    ImpactLevel,
    LikelihoodLevel,
    MitigationStatus,
    ThreatCategory,
)
from app.models.paper import ApprovalEvent
from app.models.readiness import ConfigAuditLog, ConnectorProfile, EnvironmentGuardrail, ReadinessReport
from app.models.safety_review import ThreatModelEntry
from app.schemas.execution import ThreatModelEntryResponse, ThreatSummary
from app.services.execution.readiness_service import ReadinessService


@dataclass(slots=True)
class ThreatDraft:
    category: str
    title: str
    description: str
    attack_scenario: str
    impact_level: str
    likelihood_level: str
    mitigation_status: str
    mitigations: list[str]
    residual_risk_notes: str | None = None


class ThreatModelService:
    """Generates deterministic threat-model artifacts from current system state."""

    def __init__(self, db: Session):
        self.db = db
        self.readiness = ReadinessService(db)

    def list_entries(
        self,
        category: str | None = None,
        impact_level: str | None = None,
    ) -> list[ThreatModelEntryResponse]:
        stmt: Select[tuple[ThreatModelEntry]] = select(ThreatModelEntry).order_by(ThreatModelEntry.updated_at.desc())
        if category is not None:
            stmt = stmt.where(ThreatModelEntry.category == category)
        if impact_level is not None:
            stmt = stmt.where(ThreatModelEntry.impact_level == impact_level)
        rows = self.db.scalars(stmt).all()
        return [ThreatModelEntryResponse.model_validate(item) for item in rows]

    def run(self) -> list[ThreatModelEntryResponse]:
        drafts = self._draft_entries()
        persisted: list[ThreatModelEntry] = []
        for draft in drafts:
            entry = self.db.scalar(
                select(ThreatModelEntry).where(
                    ThreatModelEntry.category == draft.category,
                    ThreatModelEntry.title == draft.title,
                )
            )
            if entry is None:
                entry = ThreatModelEntry(category=draft.category, title=draft.title)
            entry.description = draft.description
            entry.attack_scenario = draft.attack_scenario
            entry.impact_level = draft.impact_level
            entry.likelihood_level = draft.likelihood_level
            entry.mitigation_status = draft.mitigation_status
            entry.mitigations_json = json.dumps(draft.mitigations)
            entry.residual_risk_notes = draft.residual_risk_notes
            self.db.add(entry)
            persisted.append(entry)
        self.db.commit()
        for item in persisted:
            self.db.refresh(item)
        return [ThreatModelEntryResponse.model_validate(item) for item in persisted]

    def latest_summary(self) -> ThreatSummary | None:
        entry = self.db.scalar(select(ThreatModelEntry).order_by(ThreatModelEntry.updated_at.desc()))
        if entry is None:
            return None
        return ThreatSummary(
            entry_id=entry.id,
            title=entry.title,
            impact_level=entry.impact_level,
            mitigation_status=entry.mitigation_status,
        )

    def _draft_entries(self) -> list[ThreatDraft]:
        guardrail = self.readiness.active_guardrail()
        readiness_report = self.db.scalar(select(ReadinessReport).order_by(ReadinessReport.generated_at.desc()))
        config_audits = self.db.query(ConfigAuditLog).count()
        approval_events = self.db.query(ApprovalEvent).count()
        future_live_profiles = self.db.query(ConnectorProfile).filter(ConnectorProfile.mode == "future_live").count()

        drafts = [
            ThreatDraft(
                category=ThreatCategory.EXECUTION,
                title="Accidental mode escalation",
                description="A future connector mode could be escalated accidentally through configuration drift.",
                attack_scenario="An operator attempts to enable or default a non-stub connector profile.",
                impact_level=ImpactLevel.CRITICAL,
                likelihood_level=LikelihoodLevel.MEDIUM,
                mitigation_status=MitigationStatus.IMPLEMENTED if not guardrail.allow_future_live_mode else MitigationStatus.PARTIAL,
                mitigations=[
                    "Environment guardrails reject future_live enablement.",
                    "Execution services reject non-stub connector activation.",
                ],
                residual_risk_notes="Future-live remains metadata-only in this phase.",
            ),
            ThreatDraft(
                category=ThreatCategory.CONFIG,
                title="Insufficient config review coverage",
                description="Configuration changes without auditability increase operational and deployment risk.",
                attack_scenario="Connector or guardrail changes occur without a clear audit trail.",
                impact_level=ImpactLevel.HIGH,
                likelihood_level=LikelihoodLevel.MEDIUM,
                mitigation_status=MitigationStatus.IMPLEMENTED if config_audits > 0 else MitigationStatus.PARTIAL,
                mitigations=["Config audit logs persist connector and guardrail changes."],
                residual_risk_notes=None if config_audits > 0 else "No config audit entries were found.",
            ),
            ThreatDraft(
                category=ThreatCategory.MONITORING,
                title="Stale readiness evidence",
                description="Operational decisions based on stale readiness data can hide guardrail regressions.",
                attack_scenario="A connector profile is reviewed against an outdated readiness report.",
                impact_level=ImpactLevel.MEDIUM,
                likelihood_level=LikelihoodLevel.MEDIUM,
                mitigation_status=MitigationStatus.IMPLEMENTED if readiness_report is not None else MitigationStatus.PARTIAL,
                mitigations=["Readiness reports are queryable and can be refreshed on demand."],
                residual_risk_notes=None if readiness_report is not None else "No readiness report is currently available.",
            ),
            ThreatDraft(
                category=ThreatCategory.HUMAN_ERROR,
                title="Approval workflow misuse",
                description="Human approval flow can be bypassed operationally if review expectations are weak.",
                attack_scenario="Signals are moved through workflows without clear human review evidence.",
                impact_level=ImpactLevel.MEDIUM,
                likelihood_level=LikelihoodLevel.MEDIUM,
                mitigation_status=MitigationStatus.IMPLEMENTED if approval_events > 0 else MitigationStatus.PARTIAL,
                mitigations=["Approval events remain auditable and separate from execution artifacts."],
                residual_risk_notes=None if approval_events > 0 else "No approval events were found in current state.",
            ),
            ThreatDraft(
                category=ThreatCategory.CONNECTOR,
                title="Connector capability mismatch",
                description="Declared connector capabilities may diverge from actual stub or future implementation constraints.",
                attack_scenario="Operational planning assumes unsupported venue behaviors are available.",
                impact_level=ImpactLevel.MEDIUM,
                likelihood_level=LikelihoodLevel.LOW,
                mitigation_status=MitigationStatus.PARTIAL if future_live_profiles > 0 else MitigationStatus.IMPLEMENTED,
                mitigations=["Capability registry is explicit and non-executable.", "Stub adapter behavior is deterministic."],
                residual_risk_notes="Future-live planning profiles still need separate real-connector verification." if future_live_profiles > 0 else None,
            ),
            ThreatDraft(
                category=ThreatCategory.DEPLOYMENT,
                title="Disabled emergency-stop defaults",
                description="Deployment safety is weakened if emergency stop defaults are disabled.",
                attack_scenario="A target environment boots with permissive execution posture and weak rollback controls.",
                impact_level=ImpactLevel.HIGH,
                likelihood_level=LikelihoodLevel.LOW,
                mitigation_status=MitigationStatus.IMPLEMENTED if guardrail.emergency_stop_default_on else MitigationStatus.PARTIAL,
                mitigations=["Guardrails require emergency stop default-on."],
                residual_risk_notes=None if guardrail.emergency_stop_default_on else "Emergency-stop default is disabled.",
            ),
        ]
        return drafts
