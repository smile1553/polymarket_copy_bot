from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMBaseModel


class ExecutionRequestCreateRequest(BaseModel):
    signal_id_ref: int | None = None
    paper_order_id_ref: int | None = None
    execution_mode: str = "dry_run"
    requested_action: str = "place_order"
    trader_id_ref: int | None = None
    market_id_ref: int | None = None
    outcome_id_ref: int | None = None
    side: str | None = Field(default=None, max_length=20)
    requested_price: float | None = None
    requested_quantity: float | None = None


class ConnectorProfileCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    venue_name: str = Field(min_length=1, max_length=64)
    mode: str
    is_enabled: bool = False
    is_default: bool = False
    capabilities_json: dict[str, object] | None = None
    config_schema_json: dict[str, object] | None = None
    notes: str | None = None
    actor: str | None = Field(default=None, max_length=255)


class ConnectorProfileUpdateRequest(BaseModel):
    mode: str | None = None
    is_enabled: bool | None = None
    is_default: bool | None = None
    capabilities_json: dict[str, object] | None = None
    config_schema_json: dict[str, object] | None = None
    notes: str | None = None
    actor: str | None = Field(default=None, max_length=255)


class EnvironmentGuardrailCreateRequest(BaseModel):
    environment_name: str = Field(min_length=1, max_length=100)
    allow_stub_execution: bool = True
    allow_future_live_mode: bool = False
    require_explicit_live_opt_in: bool = True
    require_dual_confirmation: bool = True
    require_readiness_pass: bool = True
    emergency_stop_default_on: bool = True
    metadata_json: dict[str, object] | None = None
    actor: str | None = Field(default=None, max_length=255)


class EnvironmentGuardrailUpdateRequest(BaseModel):
    allow_stub_execution: bool | None = None
    allow_future_live_mode: bool | None = None
    require_explicit_live_opt_in: bool | None = None
    require_dual_confirmation: bool | None = None
    require_readiness_pass: bool | None = None
    emergency_stop_default_on: bool | None = None
    metadata_json: dict[str, object] | None = None
    actor: str | None = Field(default=None, max_length=255)


class OperationalRunbookCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    runbook_type: str
    version: str = Field(min_length=1, max_length=64)
    content_markdown: str = Field(min_length=1)
    is_active: bool = True


class OperationalRunbookUpdateRequest(BaseModel):
    version: str | None = Field(default=None, min_length=1, max_length=64)
    content_markdown: str | None = None
    is_active: bool | None = None


class DeploymentChecklistRunRequest(BaseModel):
    name: str | None = None
    environment_name: str | None = None
    checklist_type: str = "pre_deploy"


class SecurityReviewRunRequest(BaseModel):
    report_name: str | None = None
    environment_name: str | None = None


class ExecutionRequestResponse(ORMBaseModel):
    id: int
    signal_id_ref: int | None
    paper_order_id_ref: int | None
    execution_mode: str
    requested_action: str
    trader_id_ref: int | None
    market_id_ref: int | None
    outcome_id_ref: int | None
    side: str | None
    requested_price: float | None
    requested_quantity: float | None
    status: str
    validation_summary_json: str | None
    request_payload_json: str | None
    response_payload_json: str | None
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime


class ConnectorProfileResponse(ORMBaseModel):
    id: int
    name: str
    venue_name: str
    mode: str
    is_enabled: bool
    is_default: bool
    capabilities_json: str | None
    config_schema_json: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class EnvironmentGuardrailResponse(ORMBaseModel):
    id: int
    environment_name: str
    allow_stub_execution: bool
    allow_future_live_mode: bool
    require_explicit_live_opt_in: bool
    require_dual_confirmation: bool
    require_readiness_pass: bool
    emergency_stop_default_on: bool
    metadata_json: str | None
    created_at: datetime
    updated_at: datetime


class ReadinessReportResponse(ORMBaseModel):
    id: int
    connector_profile_id_ref: int | None
    signer_profile_id_ref: int | None
    report_name: str
    status: str
    checks_total: int
    checks_passed: int
    checks_failed: int
    checks_warning: int
    result_json: str
    notes: str | None
    generated_at: datetime
    created_at: datetime


class ThreatModelEntryResponse(ORMBaseModel):
    id: int
    category: str
    title: str
    description: str
    attack_scenario: str
    impact_level: str
    likelihood_level: str
    mitigation_status: str
    mitigations_json: str | None
    residual_risk_notes: str | None
    created_at: datetime
    updated_at: datetime


class DeploymentChecklistResponse(ORMBaseModel):
    id: int
    name: str
    environment_name: str
    checklist_type: str
    status: str
    items_total: int
    items_passed: int
    items_failed: int
    items_warning: int
    result_json: str
    notes: str | None
    generated_at: datetime
    created_at: datetime


class OperationalRunbookResponse(ORMBaseModel):
    id: int
    name: str
    runbook_type: str
    version: str
    content_markdown: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SecurityReviewReportResponse(ORMBaseModel):
    id: int
    report_name: str
    environment_name: str
    overall_status: str
    findings_total: int
    findings_critical: int
    findings_high: int
    findings_medium: int
    findings_low: int
    report_json: str
    notes: str | None
    generated_at: datetime
    created_at: datetime


class ConfigAuditLogResponse(ORMBaseModel):
    id: int
    actor: str | None
    config_type: str
    reference_id: int | None
    action_type: str
    before_json: str | None
    after_json: str | None
    notes: str | None
    created_at: datetime


class ExecutionAuditLogResponse(ORMBaseModel):
    id: int
    execution_request_id_ref: int | None
    event_type: str
    event_level: str
    message: str
    metadata_json: str | None
    created_at: datetime


class VenueOrderEventResponse(ORMBaseModel):
    id: int
    venue_order_id_ref: int | None
    event_type: str
    event_message: str
    metadata_json: str | None
    created_at: datetime


class VenueOrderResponse(ORMBaseModel):
    id: int
    execution_request_id_ref: int | None
    venue_name: str
    venue_order_id: str
    client_order_id: str
    action_type: str
    status: str
    request_payload_json: str | None
    response_payload_json: str | None
    created_at: datetime
    updated_at: datetime


class VenueOrderDetailResponse(VenueOrderResponse):
    events: list[VenueOrderEventResponse]


class ConnectorProfileSummary(BaseModel):
    id: int
    name: str
    venue_name: str
    mode: str
    is_enabled: bool
    is_default: bool


class ReadinessStatusSummary(BaseModel):
    report_id: int
    status: str
    generated_at: datetime


class ThreatSummary(BaseModel):
    entry_id: int
    title: str
    impact_level: str
    mitigation_status: str


class ChecklistSummary(BaseModel):
    checklist_id: int
    checklist_type: str
    status: str
    generated_at: datetime


class SecurityReviewSummary(BaseModel):
    report_id: int
    overall_status: str
    generated_at: datetime


class RunbookSummary(BaseModel):
    id: int
    name: str
    runbook_type: str
    version: str
    is_active: bool


class EnvironmentGuardrailSummary(BaseModel):
    id: int | None
    environment_name: str
    allow_stub_execution: bool
    allow_future_live_mode: bool
    require_explicit_live_opt_in: bool
    require_dual_confirmation: bool
    require_readiness_pass: bool
    emergency_stop_default_on: bool


class ExecutionRequestDetailResponse(ExecutionRequestResponse):
    audit_logs: list[ExecutionAuditLogResponse]
    venue_orders: list[VenueOrderResponse]
    connector_profile: ConnectorProfileSummary | None = None
    readiness_status_summary: ReadinessStatusSummary | None = None
    active_environment_guardrail: EnvironmentGuardrailSummary | None = None
    capability_summary: dict[str, bool] | None = None
    latest_threat_summary: ThreatSummary | None = None
    latest_checklist_summary: ChecklistSummary | None = None
    latest_security_review_summary: SecurityReviewSummary | None = None
    linked_runbooks: list[RunbookSummary] = []


class ConnectorHealthResponse(BaseModel):
    venue_name: str
    ok: bool
    mode: str
    message: str
    payload: dict[str, object]


class ExecutionValidationResponse(BaseModel):
    execution_request_id: int
    status: str
    valid: bool
    summary: dict[str, object]
    failure_reason: str | None


class SignerProfileCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    mode: str
    is_active: bool = False
    description: str | None = None


class SignerProfileUpdateRequest(BaseModel):
    mode: str | None = None
    is_active: bool | None = None
    description: str | None = None


class SignerProfileResponse(ORMBaseModel):
    id: int
    name: str
    mode: str
    is_active: bool
    description: str | None
    created_at: datetime
    updated_at: datetime
