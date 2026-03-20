import pytest
from sqlalchemy import select

from app.core.enums import BoundaryExecutionMode, ExecutionRequestStatus
from app.models.execution import ExecutionAuditLog, ExecutionRequest, SignerProfile
from app.models.venue import VenueOrder
from app.schemas.execution import ExecutionRequestCreateRequest
from app.services.execution.adapters import StubStateTransitionError
from app.services.execution.execution_service import ExecutionService
from app.services.execution.preflight_service import ExecutionPreflightService


def test_preflight_validation_passes_for_valid_request(db_session, execution_dataset):
    signal = execution_dataset["signal"]
    market = execution_dataset["market"]
    outcome = execution_dataset["outcome"]
    trader = execution_dataset["trader"]

    request = ExecutionRequest(
        signal_id_ref=signal.id,
        execution_mode=BoundaryExecutionMode.DRY_RUN,
        requested_action="place_order",
        trader_id_ref=trader.id,
        market_id_ref=market.id,
        outcome_id_ref=outcome.id,
        side="buy",
        requested_price=0.61,
        requested_quantity=20.0,
        status=ExecutionRequestStatus.PENDING,
    )
    db_session.add(request)
    db_session.commit()

    result = ExecutionPreflightService(db_session).validate_request(request)

    assert result.valid is True
    assert "signer_profile" in result.summary["checks"]


def test_preflight_validation_rejects_when_signer_disabled(db_session, execution_dataset):
    signal = execution_dataset["signal"]
    trader = execution_dataset["trader"]
    market = execution_dataset["market"]
    outcome = execution_dataset["outcome"]

    active_signer = db_session.scalar(select(SignerProfile).where(SignerProfile.is_active.is_(True)))
    active_signer.is_active = False
    db_session.add(active_signer)
    db_session.commit()

    request = ExecutionRequest(
        signal_id_ref=signal.id,
        execution_mode=BoundaryExecutionMode.DRY_RUN,
        requested_action="place_order",
        trader_id_ref=trader.id,
        market_id_ref=market.id,
        outcome_id_ref=outcome.id,
        side="buy",
        requested_price=0.61,
        requested_quantity=20.0,
        status=ExecutionRequestStatus.PENDING,
    )
    db_session.add(request)
    db_session.commit()

    result = ExecutionPreflightService(db_session).validate_request(request)

    assert result.valid is False
    assert "signer" in (result.failure_reason or "").lower()


def test_dry_run_execution_flow_creates_audit_logs(db_session, execution_dataset):
    signal = execution_dataset["signal"]
    service = ExecutionService(db_session)
    created = service.create_request(
        ExecutionRequestCreateRequest(
            signal_id_ref=signal.id,
            execution_mode="dry_run",
            requested_action="place_order",
            trader_id_ref=execution_dataset["trader"].id,
            market_id_ref=execution_dataset["market"].id,
            outcome_id_ref=execution_dataset["outcome"].id,
            side="buy",
            requested_price=0.61,
            requested_quantity=20.0,
        )
    )

    validation = service.validate_request(created.id)
    executed = service.execute_request(created.id)

    assert validation is not None and validation.valid is True
    assert executed is not None
    assert executed.status == "dry_run_completed"
    assert len(executed.audit_logs) >= 3
    assert db_session.scalar(select(ExecutionAuditLog).where(ExecutionAuditLog.execution_request_id_ref == created.id)) is not None


def test_stub_submission_creates_venue_order_and_events(db_session, execution_dataset):
    signal = execution_dataset["signal"]
    service = ExecutionService(db_session)
    created = service.create_request(
        ExecutionRequestCreateRequest(
            signal_id_ref=signal.id,
            execution_mode="connector_stub",
            requested_action="place_order",
            trader_id_ref=execution_dataset["trader"].id,
            market_id_ref=execution_dataset["market"].id,
            outcome_id_ref=execution_dataset["outcome"].id,
            side="buy",
            requested_price=0.61,
            requested_quantity=20.0,
        )
    )

    detail = service.submit_to_stub(created.id)

    assert detail is not None
    assert detail.status == "stub_submitted"
    assert len(detail.venue_orders) == 1
    assert detail.venue_orders[0].status == "accepted"
    assert detail.connector_profile is not None
    assert detail.active_environment_guardrail is not None
    venue_order = db_session.scalar(select(VenueOrder).where(VenueOrder.execution_request_id_ref == created.id))
    assert venue_order is not None
    assert len(venue_order.events) == 1


def test_stub_status_sync_progresses_order_to_filled(db_session, execution_dataset):
    signal = execution_dataset["signal"]
    service = ExecutionService(db_session)
    created = service.create_request(
        ExecutionRequestCreateRequest(
            signal_id_ref=signal.id,
            execution_mode="connector_stub",
            requested_action="place_order",
            trader_id_ref=execution_dataset["trader"].id,
            market_id_ref=execution_dataset["market"].id,
            outcome_id_ref=execution_dataset["outcome"].id,
            side="buy",
            requested_price=0.61,
            requested_quantity=20.0,
        )
    )
    service.submit_to_stub(created.id)

    first = service.sync_request_status(created.id)
    second = service.sync_request_status(created.id)

    assert first is not None
    assert second is not None
    assert first.venue_orders[0].status == "working"
    assert second.venue_orders[0].status == "filled"


def test_stub_cancel_rejects_terminal_order(db_session, execution_dataset):
    signal = execution_dataset["signal"]
    service = ExecutionService(db_session)
    created = service.create_request(
        ExecutionRequestCreateRequest(
            signal_id_ref=signal.id,
            execution_mode="connector_stub",
            requested_action="place_order",
            trader_id_ref=execution_dataset["trader"].id,
            market_id_ref=execution_dataset["market"].id,
            outcome_id_ref=execution_dataset["outcome"].id,
            side="buy",
            requested_price=0.61,
            requested_quantity=20.0,
        )
    )
    service.submit_to_stub(created.id)
    service.sync_request_status(created.id)
    service.sync_request_status(created.id)

    with pytest.raises(StubStateTransitionError):
        service.cancel_request(created.id)
