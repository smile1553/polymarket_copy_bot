from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.enums import ChecklistStatus, ImpactLevel, ReadinessStatus
from app.models.readiness import ReadinessReport
from app.models.safety_review import SecurityReviewReport, ThreatModelEntry
from app.schemas.execution import SecurityReviewReportResponse, SecurityReviewSummary
from app.services.execution.deployment_checklist_service import DeploymentChecklistService
from app.services.execution.readiness_service import ReadinessService
from app.services.execution.runbook_service import RunbookService
from app.services.execution.threat_model_service import ThreatModelService


class SecurityReviewService:
    """Combines threat, checklist, readiness, and audit posture into a review-only report."""

    def __init__(self, db: Session):
        self.db = db
        self.readiness = ReadinessService(db)
        self.threats = ThreatModelService(db)
        self.checklists = DeploymentChecklistService(db)
        self.runbooks = RunbookService(db)

    def list_reports(
        self,
        environment_name: str | None = None,
        status: str | None = None,
    ) -> list[SecurityReviewReportResponse]:
        stmt: Select[tuple[SecurityReviewReport]] = select(SecurityReviewReport).order_by(SecurityReviewReport.generated_at.desc())
        if environment_name is not None:
            stmt = stmt.where(SecurityReviewReport.environment_name == environment_name)
        if status is not None:
            stmt = stmt.where(SecurityReviewReport.overall_status == status)
        rows = self.db.scalars(stmt).all()
        return [SecurityReviewReportResponse.model_validate(item) for item in rows]

    def get_report(self, report_id: int) -> SecurityReviewReportResponse | None:
        report = self.db.get(SecurityReviewReport, report_id)
        if report is None:
            return None
        return SecurityReviewReportResponse.model_validate(report)

    def run(self, environment_name: str | None = None, report_name: str | None = None) -> SecurityReviewReportResponse:
        guardrail = self.readiness.active_guardrail()
        env_name = environment_name or guardrail.environment_name
        threat_entries = self.threats.run()
        latest_readiness = self.db.scalar(select(ReadinessReport).order_by(ReadinessReport.generated_at.desc()))
        security_checklist = self.checklists.run(checklist_type="security_review", environment_name=env_name)
        linked_runbooks = self.runbooks.summaries_for_types({"connector_review", "incident_response", "config_change"})
        findings = self._findings(threat_entries, latest_readiness, security_checklist)
        overall_status = self._overall_status(findings)
        report = SecurityReviewReport(
            report_name=report_name or f"{env_name}-security-review",
            environment_name=env_name,
            overall_status=overall_status,
            findings_total=len(findings),
            findings_critical=sum(1 for item in findings if item["severity"] == ImpactLevel.CRITICAL),
            findings_high=sum(1 for item in findings if item["severity"] == ImpactLevel.HIGH),
            findings_medium=sum(1 for item in findings if item["severity"] == ImpactLevel.MEDIUM),
            findings_low=sum(1 for item in findings if item["severity"] == ImpactLevel.LOW),
            report_json=json.dumps(
                {
                    "findings": findings,
                    "latest_readiness_status": latest_readiness.status if latest_readiness else None,
                    "latest_checklist_status": security_checklist.status,
                    "linked_runbooks": [item.model_dump() for item in linked_runbooks],
                    "blockers_for_future_connector": [
                        "No live connector implementation exists.",
                        "No wallet signer or secret-management path exists.",
                        "Environment guardrails still forbid future_live enablement.",
                    ],
                }
            ),
            notes="Deterministic Phase 4.5 security review report.",
            generated_at=datetime.now(UTC),
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return SecurityReviewReportResponse.model_validate(report)

    def latest_summary(self) -> SecurityReviewSummary | None:
        report = self.db.scalar(select(SecurityReviewReport).order_by(SecurityReviewReport.generated_at.desc()))
        if report is None:
            return None
        return SecurityReviewSummary(report_id=report.id, overall_status=report.overall_status, generated_at=report.generated_at)

    def _findings(
        self,
        threat_entries: list,
        readiness_report: ReadinessReport | None,
        checklist,
    ) -> list[dict[str, str]]:
        findings = [
            {"title": item.title, "severity": item.impact_level, "status": item.mitigation_status}
            for item in threat_entries
        ]
        if readiness_report is None:
            findings.append({"title": "Missing readiness report", "severity": ImpactLevel.HIGH, "status": "missing"})
        elif readiness_report.status != ReadinessStatus.PASS:
            findings.append({"title": "Non-pass readiness status", "severity": ImpactLevel.MEDIUM, "status": readiness_report.status})
        if checklist.status != ChecklistStatus.PASS:
            findings.append({"title": "Checklist not fully passing", "severity": ImpactLevel.MEDIUM, "status": checklist.status})
        return findings

    def _overall_status(self, findings: list[dict[str, str]]) -> str:
        if any(item["severity"] == ImpactLevel.CRITICAL for item in findings):
            return "fail"
        if any(item["severity"] in {ImpactLevel.HIGH, ImpactLevel.MEDIUM} for item in findings):
            return "warning"
        return "pass"
