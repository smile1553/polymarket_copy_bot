from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.enums import ChecklistStatus, DeploymentChecklistType, RunbookType
from app.models.readiness import ConfigAuditLog, ReadinessReport
from app.models.safety_review import DeploymentChecklist
from app.schemas.execution import (
    ChecklistSummary,
    DeploymentChecklistResponse,
)
from app.services.execution.readiness_service import ReadinessService
from app.services.execution.runbook_service import RunbookService


class DeploymentChecklistService:
    """Generates deterministic deployment and security checklist artifacts."""

    READINESS_STALE_AFTER = timedelta(days=7)

    def __init__(self, db: Session):
        self.db = db
        self.readiness = ReadinessService(db)
        self.runbooks = RunbookService(db)

    def list_checklists(
        self,
        environment_name: str | None = None,
        checklist_type: str | None = None,
        status: str | None = None,
    ) -> list[DeploymentChecklistResponse]:
        stmt: Select[tuple[DeploymentChecklist]] = select(DeploymentChecklist).order_by(DeploymentChecklist.generated_at.desc())
        if environment_name is not None:
            stmt = stmt.where(DeploymentChecklist.environment_name == environment_name)
        if checklist_type is not None:
            stmt = stmt.where(DeploymentChecklist.checklist_type == checklist_type)
        if status is not None:
            stmt = stmt.where(DeploymentChecklist.status == status)
        rows = self.db.scalars(stmt).all()
        return [DeploymentChecklistResponse.model_validate(item) for item in rows]

    def get_checklist(self, checklist_id: int) -> DeploymentChecklistResponse | None:
        checklist = self.db.get(DeploymentChecklist, checklist_id)
        if checklist is None:
            return None
        return DeploymentChecklistResponse.model_validate(checklist)

    def run(self, checklist_type: str, environment_name: str | None = None, name: str | None = None) -> DeploymentChecklistResponse:
        guardrail = self.readiness.active_guardrail()
        env_name = environment_name or guardrail.environment_name
        latest_readiness = self.db.scalar(select(ReadinessReport).order_by(ReadinessReport.generated_at.desc()))
        audit_count = self.db.query(ConfigAuditLog).count()
        linked_runbooks = self.runbooks.summaries_for_types(self._required_runbook_types(checklist_type))

        items = [
            self._item("guardrails_present", "pass", "Environment guardrails are present."),
            self._item(
                "stub_only_execution",
                "pass" if not guardrail.allow_future_live_mode else "fail",
                "Environment remains stub-only.",
            ),
            self._item(
                "emergency_stop_default_on",
                "pass" if guardrail.emergency_stop_default_on else "fail",
                "Emergency stop default posture is enabled.",
            ),
            self._item(
                "readiness_report_fresh",
                self._readiness_status(latest_readiness),
                "Latest readiness report exists and is fresh.",
            ),
            self._item(
                "config_audit_logging",
                "pass" if audit_count > 0 else "warning",
                "Config audit logging has recorded configuration activity.",
            ),
            self._item(
                "linked_runbooks_available",
                "pass" if linked_runbooks else "warning",
                "Relevant operational runbooks are available.",
            ),
        ]
        status = self._overall_status(items)
        checklist = DeploymentChecklist(
            name=name or f"{env_name}-{checklist_type}",
            environment_name=env_name,
            checklist_type=checklist_type,
            status=status,
            items_total=len(items),
            items_passed=sum(1 for item in items if item["status"] == ChecklistStatus.PASS),
            items_failed=sum(1 for item in items if item["status"] == ChecklistStatus.FAIL),
            items_warning=sum(1 for item in items if item["status"] == ChecklistStatus.WARNING),
            result_json=json.dumps({"items": items, "linked_runbooks": [item.model_dump() for item in linked_runbooks]}),
            notes="Deterministic Phase 4.5 deployment safety checklist.",
            generated_at=datetime.now(UTC),
        )
        self.db.add(checklist)
        self.db.commit()
        self.db.refresh(checklist)
        return DeploymentChecklistResponse.model_validate(checklist)

    def latest_summary(self) -> ChecklistSummary | None:
        checklist = self.db.scalar(select(DeploymentChecklist).order_by(DeploymentChecklist.generated_at.desc()))
        if checklist is None:
            return None
        return ChecklistSummary(
            checklist_id=checklist.id,
            checklist_type=checklist.checklist_type,
            status=checklist.status,
            generated_at=checklist.generated_at,
        )

    def _required_runbook_types(self, checklist_type: str) -> set[str]:
        mapping = {
            DeploymentChecklistType.PRE_DEPLOY: {RunbookType.ROLLBACK, RunbookType.CONFIG_CHANGE},
            DeploymentChecklistType.PRE_ENABLE: {RunbookType.EMERGENCY_STOP, RunbookType.CONNECTOR_REVIEW},
            DeploymentChecklistType.SECURITY_REVIEW: {RunbookType.CONNECTOR_REVIEW, RunbookType.CONFIG_CHANGE},
            DeploymentChecklistType.INCIDENT_READINESS: {RunbookType.INCIDENT_RESPONSE, RunbookType.EMERGENCY_STOP},
        }
        return mapping.get(checklist_type, {RunbookType.CONFIG_CHANGE})

    def _readiness_status(self, readiness_report: ReadinessReport | None) -> str:
        if readiness_report is None:
            return ChecklistStatus.FAIL
        generated_at = readiness_report.generated_at
        if generated_at.tzinfo is None:
            generated_at = generated_at.replace(tzinfo=UTC)
        if datetime.now(UTC) - generated_at > self.READINESS_STALE_AFTER:
            return ChecklistStatus.WARNING
        return ChecklistStatus.PASS

    def _overall_status(self, items: list[dict[str, str]]) -> str:
        if any(item["status"] == ChecklistStatus.FAIL for item in items):
            return ChecklistStatus.FAIL
        if any(item["status"] == ChecklistStatus.WARNING for item in items):
            return ChecklistStatus.WARNING
        return ChecklistStatus.PASS

    def _item(self, name: str, status: str, message: str) -> dict[str, str]:
        return {"name": name, "status": status, "message": message}
