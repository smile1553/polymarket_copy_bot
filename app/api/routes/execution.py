from datetime import datetime

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import DbSession
from app.schemas.execution import (
    ConfigAuditLogResponse,
    ConnectorHealthResponse,
    DeploymentChecklistRunRequest,
    DeploymentChecklistResponse,
    ConnectorProfileCreateRequest,
    ConnectorProfileResponse,
    ConnectorProfileUpdateRequest,
    EnvironmentGuardrailCreateRequest,
    EnvironmentGuardrailResponse,
    EnvironmentGuardrailUpdateRequest,
    OperationalRunbookCreateRequest,
    OperationalRunbookResponse,
    OperationalRunbookUpdateRequest,
    ExecutionRequestCreateRequest,
    ExecutionRequestDetailResponse,
    ExecutionRequestResponse,
    ExecutionValidationResponse,
    ReadinessReportResponse,
    SecurityReviewReportResponse,
    SecurityReviewRunRequest,
    SignerProfileCreateRequest,
    SignerProfileResponse,
    SignerProfileUpdateRequest,
    ThreatModelEntryResponse,
    VenueOrderDetailResponse,
    VenueOrderResponse,
)
from app.services.execution.adapters import VenueAdapterError
from app.services.execution.deployment_checklist_service import DeploymentChecklistService
from app.services.execution.execution_service import ExecutionService
from app.services.execution.readiness_service import ReadinessService
from app.services.execution.runbook_service import RunbookService
from app.services.execution.security_review_service import SecurityReviewService
from app.services.execution.threat_model_service import ThreatModelService

router = APIRouter(prefix="/api/execution", tags=["execution"])


def _raise_adapter_error(exc: VenueAdapterError) -> None:
    raise HTTPException(status_code=409, detail=exc.to_dict())


def _raise_guardrail_error(exc: ValueError) -> None:
    raise HTTPException(status_code=409, detail={"error_type": exc.__class__.__name__, "message": str(exc)})


@router.post("/requests", response_model=ExecutionRequestResponse, status_code=status.HTTP_201_CREATED)
def create_execution_request(payload: ExecutionRequestCreateRequest, db: DbSession) -> ExecutionRequestResponse:
    return ExecutionService(db).create_request(payload)


@router.get("/requests", response_model=list[ExecutionRequestResponse])
def list_execution_requests(
    db: DbSession,
    status: str | None = None,
    execution_mode: str | None = None,
    trader_id: int | None = None,
    market_id: int | None = None,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> list[ExecutionRequestResponse]:
    return ExecutionService(db).list_requests(
        status=status,
        execution_mode=execution_mode,
        trader_id=trader_id,
        market_id=market_id,
        started_from=start_date,
        started_to=end_date,
    )


@router.get("/requests/{request_id}", response_model=ExecutionRequestDetailResponse)
def get_execution_request(request_id: int, db: DbSession) -> ExecutionRequestDetailResponse:
    result = ExecutionService(db).get_request(request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Execution request not found.")
    return result


@router.post("/requests/{request_id}/validate", response_model=ExecutionValidationResponse)
def validate_execution_request(request_id: int, db: DbSession) -> ExecutionValidationResponse:
    result = ExecutionService(db).validate_request(request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Execution request not found.")
    return result


@router.post("/requests/{request_id}/execute", response_model=ExecutionRequestDetailResponse)
def execute_execution_request(request_id: int, db: DbSession) -> ExecutionRequestDetailResponse:
    try:
        result = ExecutionService(db).execute_request(request_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Execution request not found.")
        return result
    except VenueAdapterError as exc:
        _raise_adapter_error(exc)


@router.post("/requests/{request_id}/submit-to-stub", response_model=ExecutionRequestDetailResponse)
def submit_execution_request_to_stub(request_id: int, db: DbSession) -> ExecutionRequestDetailResponse:
    try:
        result = ExecutionService(db).submit_to_stub(request_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Execution request not found.")
        return result
    except VenueAdapterError as exc:
        _raise_adapter_error(exc)


@router.post("/requests/{request_id}/cancel", response_model=ExecutionRequestDetailResponse)
def cancel_execution_request(request_id: int, db: DbSession) -> ExecutionRequestDetailResponse:
    try:
        result = ExecutionService(db).cancel_request(request_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Execution request not found.")
        return result
    except VenueAdapterError as exc:
        _raise_adapter_error(exc)


@router.get("/requests/{request_id}/status", response_model=ExecutionRequestDetailResponse)
def get_execution_request_status(request_id: int, db: DbSession) -> ExecutionRequestDetailResponse:
    try:
        result = ExecutionService(db).sync_request_status(request_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Execution request not found.")
        return result
    except VenueAdapterError as exc:
        _raise_adapter_error(exc)


@router.get("/connectors/health", response_model=list[ConnectorHealthResponse])
def list_connector_health(db: DbSession) -> list[ConnectorHealthResponse]:
    return ExecutionService(db).connector_health()


@router.get("/connectors", response_model=list[ConnectorProfileResponse])
def list_connector_profiles(
    db: DbSession,
    venue_name: str | None = None,
    mode: str | None = None,
) -> list[ConnectorProfileResponse]:
    return ReadinessService(db).list_connector_profiles(venue_name=venue_name, mode=mode)


@router.get("/connectors/{connector_id}", response_model=ConnectorProfileResponse)
def get_connector_profile(connector_id: int, db: DbSession) -> ConnectorProfileResponse:
    result = ReadinessService(db).get_connector_profile(connector_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Connector profile not found.")
    return result


@router.post("/connectors", response_model=ConnectorProfileResponse, status_code=status.HTTP_201_CREATED)
def create_connector_profile(payload: ConnectorProfileCreateRequest, db: DbSession) -> ConnectorProfileResponse:
    try:
        return ReadinessService(db).create_connector_profile(payload)
    except ValueError as exc:
        _raise_guardrail_error(exc)


@router.patch("/connectors/{connector_id}", response_model=ConnectorProfileResponse)
def update_connector_profile(
    connector_id: int,
    payload: ConnectorProfileUpdateRequest,
    db: DbSession,
) -> ConnectorProfileResponse:
    try:
        result = ReadinessService(db).update_connector_profile(connector_id, payload)
        if result is None:
            raise HTTPException(status_code=404, detail="Connector profile not found.")
        return result
    except ValueError as exc:
        _raise_guardrail_error(exc)


@router.get("/connectors/{connector_id}/readiness", response_model=ReadinessReportResponse)
def get_connector_readiness(connector_id: int, db: DbSession) -> ReadinessReportResponse:
    result = ReadinessService(db).get_connector_readiness(connector_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Readiness report not found for connector profile.")
    return result


@router.post("/connectors/{connector_id}/readiness/run", response_model=ReadinessReportResponse, status_code=status.HTTP_201_CREATED)
def run_connector_readiness(connector_id: int, db: DbSession) -> ReadinessReportResponse:
    result = ReadinessService(db).run_readiness_review(connector_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Connector profile not found.")
    return result


@router.get("/guardrails", response_model=list[EnvironmentGuardrailResponse])
def list_environment_guardrails(
    db: DbSession,
    environment_name: str | None = None,
) -> list[EnvironmentGuardrailResponse]:
    return ReadinessService(db).list_guardrails(environment_name=environment_name)


@router.post("/guardrails", response_model=EnvironmentGuardrailResponse, status_code=status.HTTP_201_CREATED)
def create_environment_guardrail(
    payload: EnvironmentGuardrailCreateRequest,
    db: DbSession,
) -> EnvironmentGuardrailResponse:
    try:
        return ReadinessService(db).create_guardrail(payload)
    except ValueError as exc:
        _raise_guardrail_error(exc)


@router.patch("/guardrails/{guardrail_id}", response_model=EnvironmentGuardrailResponse)
def update_environment_guardrail(
    guardrail_id: int,
    payload: EnvironmentGuardrailUpdateRequest,
    db: DbSession,
) -> EnvironmentGuardrailResponse:
    try:
        result = ReadinessService(db).update_guardrail(guardrail_id, payload)
        if result is None:
            raise HTTPException(status_code=404, detail="Environment guardrail not found.")
        return result
    except ValueError as exc:
        _raise_guardrail_error(exc)


@router.get("/readiness-reports", response_model=list[ReadinessReportResponse])
def list_readiness_reports(
    db: DbSession,
    status: str | None = None,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> list[ReadinessReportResponse]:
    return ReadinessService(db).list_readiness_reports(status=status, started_from=start_date, started_to=end_date)


@router.get("/readiness-reports/{report_id}", response_model=ReadinessReportResponse)
def get_readiness_report(report_id: int, db: DbSession) -> ReadinessReportResponse:
    result = ReadinessService(db).get_readiness_report(report_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Readiness report not found.")
    return result


@router.get("/config-audit-logs", response_model=list[ConfigAuditLogResponse])
def list_config_audit_logs(
    db: DbSession,
    config_type: str | None = None,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> list[ConfigAuditLogResponse]:
    return ReadinessService(db).list_config_audit_logs(
        config_type=config_type,
        started_from=start_date,
        started_to=end_date,
    )


@router.get("/threat-model", response_model=list[ThreatModelEntryResponse])
def list_threat_model(
    db: DbSession,
    category: str | None = None,
    impact_level: str | None = None,
) -> list[ThreatModelEntryResponse]:
    return ThreatModelService(db).list_entries(category=category, impact_level=impact_level)


@router.post("/threat-model/run", response_model=list[ThreatModelEntryResponse], status_code=status.HTTP_201_CREATED)
def run_threat_model(db: DbSession) -> list[ThreatModelEntryResponse]:
    return ThreatModelService(db).run()


@router.get("/checklists", response_model=list[DeploymentChecklistResponse])
def list_checklists(
    db: DbSession,
    environment_name: str | None = None,
    checklist_type: str | None = None,
    status: str | None = None,
) -> list[DeploymentChecklistResponse]:
    return DeploymentChecklistService(db).list_checklists(
        environment_name=environment_name,
        checklist_type=checklist_type,
        status=status,
    )


@router.get("/checklists/{checklist_id}", response_model=DeploymentChecklistResponse)
def get_checklist(checklist_id: int, db: DbSession) -> DeploymentChecklistResponse:
    result = DeploymentChecklistService(db).get_checklist(checklist_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Deployment checklist not found.")
    return result


@router.post("/checklists/run", response_model=DeploymentChecklistResponse, status_code=status.HTTP_201_CREATED)
def run_checklist(payload: DeploymentChecklistRunRequest, db: DbSession) -> DeploymentChecklistResponse:
    return DeploymentChecklistService(db).run(
        checklist_type=payload.checklist_type,
        environment_name=payload.environment_name,
        name=payload.name,
    )


@router.get("/runbooks", response_model=list[OperationalRunbookResponse])
def list_runbooks(
    db: DbSession,
    runbook_type: str | None = None,
) -> list[OperationalRunbookResponse]:
    return RunbookService(db).list_runbooks(runbook_type=runbook_type)


@router.get("/runbooks/{runbook_id}", response_model=OperationalRunbookResponse)
def get_runbook(runbook_id: int, db: DbSession) -> OperationalRunbookResponse:
    result = RunbookService(db).get_runbook(runbook_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Operational runbook not found.")
    return result


@router.post("/runbooks", response_model=OperationalRunbookResponse, status_code=status.HTTP_201_CREATED)
def create_runbook(payload: OperationalRunbookCreateRequest, db: DbSession) -> OperationalRunbookResponse:
    return RunbookService(db).create_runbook(payload)


@router.patch("/runbooks/{runbook_id}", response_model=OperationalRunbookResponse)
def update_runbook(
    runbook_id: int,
    payload: OperationalRunbookUpdateRequest,
    db: DbSession,
) -> OperationalRunbookResponse:
    result = RunbookService(db).update_runbook(runbook_id, payload)
    if result is None:
        raise HTTPException(status_code=404, detail="Operational runbook not found.")
    return result


@router.get("/security-reviews", response_model=list[SecurityReviewReportResponse])
def list_security_reviews(
    db: DbSession,
    environment_name: str | None = None,
    status: str | None = None,
) -> list[SecurityReviewReportResponse]:
    return SecurityReviewService(db).list_reports(environment_name=environment_name, status=status)


@router.get("/security-reviews/{report_id}", response_model=SecurityReviewReportResponse)
def get_security_review(report_id: int, db: DbSession) -> SecurityReviewReportResponse:
    result = SecurityReviewService(db).get_report(report_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Security review report not found.")
    return result


@router.post("/security-reviews/run", response_model=SecurityReviewReportResponse, status_code=status.HTTP_201_CREATED)
def run_security_review(payload: SecurityReviewRunRequest, db: DbSession) -> SecurityReviewReportResponse:
    return SecurityReviewService(db).run(environment_name=payload.environment_name, report_name=payload.report_name)


@router.get("/venue-orders", response_model=list[VenueOrderResponse])
def list_venue_orders(
    db: DbSession,
    status: str | None = None,
    venue_name: str | None = None,
    action_type: str | None = None,
    execution_request_id: int | None = None,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> list[VenueOrderResponse]:
    return ExecutionService(db).list_venue_orders(
        status=status,
        venue_name=venue_name,
        action_type=action_type,
        execution_request_id=execution_request_id,
        started_from=start_date,
        started_to=end_date,
    )


@router.get("/venue-orders/{venue_order_id}", response_model=VenueOrderDetailResponse)
def get_venue_order(venue_order_id: int, db: DbSession) -> VenueOrderDetailResponse:
    result = ExecutionService(db).get_venue_order(venue_order_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Venue order not found.")
    return result


@router.get("/signers", response_model=list[SignerProfileResponse])
def list_signers(db: DbSession) -> list[SignerProfileResponse]:
    return ExecutionService(db).list_signers()


@router.post("/signers", response_model=SignerProfileResponse, status_code=status.HTTP_201_CREATED)
def create_signer(payload: SignerProfileCreateRequest, db: DbSession) -> SignerProfileResponse:
    return ExecutionService(db).create_signer(payload)


@router.patch("/signers/{signer_id}", response_model=SignerProfileResponse)
def update_signer(signer_id: int, payload: SignerProfileUpdateRequest, db: DbSession) -> SignerProfileResponse:
    result = ExecutionService(db).update_signer(signer_id, payload)
    if result is None:
        raise HTTPException(status_code=404, detail="Signer profile not found.")
    return result
