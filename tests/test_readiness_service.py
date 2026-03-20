import pytest

from app.core.enums import ConnectorProfileMode
from app.models.readiness import ConfigAuditLog, ConnectorProfile, ReadinessReport
from app.schemas.execution import (
    ConnectorProfileCreateRequest,
    ConnectorProfileUpdateRequest,
    EnvironmentGuardrailCreateRequest,
)
from app.services.execution.readiness_service import ReadinessService


def test_readiness_service_generates_report(db_session, execution_dataset):
    service = ReadinessService(db_session)
    connector = db_session.query(ConnectorProfile).filter(ConnectorProfile.is_default.is_(True)).one()

    report = service.run_readiness_review(connector.id)

    assert report is not None
    assert report.status == "pass"
    assert db_session.query(ReadinessReport).count() >= 1


def test_guardrail_prevents_future_live_connector_creation(db_session, execution_dataset):
    service = ReadinessService(db_session)

    with pytest.raises(ValueError):
        service.create_connector_profile(
            ConnectorProfileCreateRequest(
                name="future-live-attempt",
                venue_name="polymarket_stub",
                mode=ConnectorProfileMode.FUTURE_LIVE,
                is_enabled=False,
                is_default=False,
                actor="tester",
            )
        )


def test_guardrail_requires_emergency_stop_default_on(db_session):
    service = ReadinessService(db_session)

    with pytest.raises(ValueError):
        service.create_guardrail(
            EnvironmentGuardrailCreateRequest(
                environment_name="unsafe",
                emergency_stop_default_on=False,
                actor="tester",
            )
        )


def test_config_audit_log_created_for_connector_update(db_session, execution_dataset):
    service = ReadinessService(db_session)
    connector = db_session.query(ConnectorProfile).filter(ConnectorProfile.is_default.is_(True)).one()

    updated = service.update_connector_profile(
        connector.id,
        ConnectorProfileUpdateRequest(notes="updated", actor="tester"),
    )

    assert updated is not None
    assert db_session.query(ConfigAuditLog).filter(ConfigAuditLog.reference_id == connector.id).count() >= 1
