from datetime import datetime

from app.schemas.analytics import PaperPerformanceSummary, StrategyDiagnosticResponse
from app.schemas.execution import (
    ExecutionAuditLogResponse,
    ExecutionRequestResponse,
    VenueOrderEventResponse,
    VenueOrderResponse,
)
from app.schemas.paper import ApprovalEventResponse, PaperFillResponse, PaperOrderResponse, PaperPositionResponse
from app.schemas.common import ORMBaseModel
from app.schemas.simulation import SimulatedTradeResponse


class SignalResponse(ORMBaseModel):
    id: int
    trader_id: int | None
    market_id: int | None
    source_trade_id: int | None
    direction: str
    confidence: float
    rationale: str
    status: str
    execution_ready: bool
    source_trade_time: datetime | None
    signal_generated_time: datetime | None
    delay_ms: int | None
    generated_at: datetime


class SignalDetailResponse(SignalResponse):
    workflow_status: str
    paper_performance_summary: PaperPerformanceSummary
    recent_diagnostics: list[StrategyDiagnosticResponse]
    approval_history: list[ApprovalEventResponse]
    related_simulations: list[SimulatedTradeResponse]
    related_paper_orders: list[PaperOrderResponse]
    related_paper_fills: list[PaperFillResponse]
    direct_paper_positions: list[PaperPositionResponse]
    related_market_positions: list[PaperPositionResponse]
    related_execution_requests: list[ExecutionRequestResponse]
    recent_execution_audit_logs: list[ExecutionAuditLogResponse]
    related_venue_orders: list[VenueOrderResponse]
    recent_venue_order_events: list[VenueOrderEventResponse]
    venue_order_status_counts: dict[str, int]
    latest_venue_order_status: str | None
