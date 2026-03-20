from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.execution import ExecutionRequestResponse, VenueOrderEventResponse, VenueOrderResponse
from app.schemas.common import ORMBaseModel


class SignalApprovalRequest(BaseModel):
    actor: str = Field(min_length=1, max_length=255)
    reason: str | None = None


class ApprovalEventResponse(ORMBaseModel):
    id: int
    signal_id_ref: int | None
    decision_type: str
    actor: str | None
    reason: str | None
    metadata_json: str | None
    created_at: datetime


class PaperFillResponse(ORMBaseModel):
    id: int
    paper_order_id_ref: int | None
    fill_price: float
    fill_quantity: float
    fee: float
    fill_time: datetime
    created_at: datetime


class PaperOrderResponse(ORMBaseModel):
    id: int
    signal_id_ref: int | None
    trader_id_ref: int | None
    market_id_ref: int | None
    outcome_id_ref: int | None
    side: str
    requested_price: float | None
    requested_quantity: float | None
    effective_price: float | None
    status: str
    execution_mode: str
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime


class AssociatedExecutionRequestResponse(ExecutionRequestResponse):
    relationship_type: str


class PaperOrderDetailResponse(PaperOrderResponse):
    associated_execution_requests: list[AssociatedExecutionRequestResponse]
    related_venue_orders: list[VenueOrderResponse]
    recent_venue_order_events: list[VenueOrderEventResponse]
    latest_venue_order_status: str | None


class PaperPositionResponse(ORMBaseModel):
    id: int
    market_id_ref: int | None
    outcome_id_ref: int | None
    side: str
    quantity: float
    avg_entry_price: float
    realized_pnl: float
    unrealized_pnl: float
    status: str
    opened_at: datetime
    closed_at: datetime | None
    updated_at: datetime


class PaperPositionSummary(BaseModel):
    open_positions: int
    closed_positions: int
    total_quantity: float
    realized_pnl: float
    unrealized_pnl: float


class SignalApprovalResponse(BaseModel):
    signal_id: int
    workflow_status: str
    approval_recorded: bool
    risk_passed: bool
    message: str
    paper_order: PaperOrderResponse | None
    paper_fill: PaperFillResponse | None
    paper_position: PaperPositionResponse | None
