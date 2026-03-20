from datetime import UTC, datetime, timedelta

from app.models.readiness import ReadinessReport
from app.models.safety_review import DeploymentChecklist, SecurityReviewReport, ThreatModelEntry
from app.services.execution.deployment_checklist_service import DeploymentChecklistService
from app.services.execution.runbook_service import RunbookService
from app.services.execution.security_review_service import SecurityReviewService
from app.services.execution.threat_model_service import ThreatModelService
from app.schemas.execution import OperationalRunbookCreateRequest


def test_threat_model_service_generates_entries(db_session, execution_dataset):
    entries = ThreatModelService(db_session).run()

    assert len(entries) >= 3
    assert db_session.query(ThreatModelEntry).count() >= 3


def test_deployment_checklist_warns_when_readiness_is_stale(db_session, execution_dataset):
    db_session.add(
        ReadinessReport(
            connector_profile_id_ref=1,
            signer_profile_id_ref=1,
            report_name="stale-readiness",
            status="pass",
            checks_total=1,
            checks_passed=1,
            checks_failed=0,
            checks_warning=0,
            result_json='{"checks":[]}',
            notes="stale",
            generated_at=datetime.now(UTC) - timedelta(days=14),
        )
    )
    db_session.commit()

    checklist = DeploymentChecklistService(db_session).run(checklist_type="pre_deploy")

    assert checklist.status in {"warning", "fail"}
    assert db_session.query(DeploymentChecklist).count() >= 1


def test_security_review_service_generates_report(db_session, execution_dataset):
    runbook_service = RunbookService(db_session)
    runbook_service.create_runbook(
        OperationalRunbookCreateRequest(
            name="Incident Response",
            runbook_type="incident_response",
            version="1.0",
            content_markdown="# Incident\n\nRespond.",
            is_active=True,
        )
    )
    runbook_service.create_runbook(
        OperationalRunbookCreateRequest(
            name="Connector Review",
            runbook_type="connector_review",
            version="1.0",
            content_markdown="# Connector\n\nReview.",
            is_active=True,
        )
    )

    report = SecurityReviewService(db_session).run()

    assert report.overall_status in {"warning", "fail", "pass"}
    assert db_session.query(SecurityReviewReport).count() >= 1
