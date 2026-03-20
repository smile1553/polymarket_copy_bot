from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import ControlStatus, PaperPositionStatus
from app.models.readiness import ConnectorProfile, ReadinessReport
from app.models.safety_review import DeploymentChecklist, SecurityReviewReport, ThreatModelEntry
from app.models.strategy import StrategyConfig
from app.schemas.execution import ExecutionRequestDetailResponse
from app.schemas.paper import PaperPositionResponse
from app.schemas.self_monitor import RecentActivityItemResponse, SelfOverviewResponse
from app.schemas.signal import SignalDetailResponse, SignalResponse
from app.services.execution.execution_service import ExecutionService
from app.services.paper_execution_service import PaperExecutionService
from app.services.self_monitor_service import SelfMonitorService
from app.services.signal_service import SignalService


TelegramOverviewData = SelfOverviewResponse
TelegramRecentItem = RecentActivityItemResponse


class TelegramPositionSnapshot(BaseModel):
    id: int
    market_id_ref: int | None
    outcome_id_ref: int | None
    side: str
    quantity: float
    avg_entry_price: float
    unrealized_pnl: float
    status: str


class TelegramSignalSummary(BaseModel):
    id: int
    direction: str
    status: str
    confidence: float
    generated_at: datetime


class TelegramExecutionSummary(BaseModel):
    id: int
    execution_mode: str
    requested_action: str
    status: str
    signal_id_ref: int | None
    failure_reason: str | None
    created_at: datetime


class TelegramSafetySummary(BaseModel):
    readiness_status: str | None
    checklist_status: str | None
    security_review_status: str | None
    threat_critical_count: int
    threat_high_count: int
    emergency_stop_active: bool
    future_live_profiles: int


class TelegramMonitorService:
    """Read-only aggregation layer for Telegram monitoring UX.

    This service intentionally avoids calling mutating review or health endpoints.
    It reads current state and already-generated artifacts only.
    """

    def __init__(self, db: Session):
        self.db = db
        self.self_monitor = SelfMonitorService(db)
        self.signals = SignalService(db)
        self.paper = PaperExecutionService(db)
        self.execution = ExecutionService(db)

    def overview(self) -> TelegramOverviewData:
        return self.self_monitor.get_overview()

    def alerts(self) -> list[TelegramRecentItem]:
        return self.self_monitor.get_recent_activity(limit=5).items

    def recent(self) -> list[TelegramRecentItem]:
        return self.self_monitor.get_recent_activity(limit=5).items

    def positions(self) -> list[TelegramPositionSnapshot]:
        rows = self.paper.list_positions(status=PaperPositionStatus.OPEN)
        return [
            TelegramPositionSnapshot(
                id=item.id,
                market_id_ref=item.market_id_ref,
                outcome_id_ref=item.outcome_id_ref,
                side=item.side,
                quantity=item.quantity,
                avg_entry_price=item.avg_entry_price,
                unrealized_pnl=item.unrealized_pnl,
                status=item.status,
            )
            for item in rows[:5]
        ]

    def signals_summary(self) -> list[TelegramSignalSummary]:
        rows = self.signals.list_signal_responses()
        return [
            TelegramSignalSummary(
                id=item.id,
                direction=item.direction,
                status=item.status,
                confidence=item.confidence,
                generated_at=item.generated_at,
            )
            for item in rows[:5]
        ]

    def signal_detail(self, signal_id: int) -> SignalDetailResponse | None:
        return self.signals.get_signal_detail(signal_id)

    def position_detail(self, position_id: int) -> PaperPositionResponse | None:
        return self.paper.get_position(position_id)

    def execution_summary(self) -> list[TelegramExecutionSummary]:
        rows = self.execution.list_requests()[:5]
        return [
            TelegramExecutionSummary(
                id=item.id,
                execution_mode=item.execution_mode,
                requested_action=item.requested_action,
                status=item.status,
                signal_id_ref=item.signal_id_ref,
                failure_reason=item.failure_reason,
                created_at=item.created_at,
            )
            for item in rows
        ]

    def execution_detail(self, request_id: int) -> ExecutionRequestDetailResponse | None:
        return self.execution.get_request(request_id)

    def safety_summary(self) -> TelegramSafetySummary:
        readiness = self.db.scalar(select(ReadinessReport).order_by(ReadinessReport.generated_at.desc()))
        checklist = self.db.scalar(select(DeploymentChecklist).order_by(DeploymentChecklist.generated_at.desc()))
        security = self.db.scalar(select(SecurityReviewReport).order_by(SecurityReviewReport.generated_at.desc()))
        threat_critical_count = self.db.query(ThreatModelEntry).filter(ThreatModelEntry.impact_level == "critical").count()
        threat_high_count = self.db.query(ThreatModelEntry).filter(ThreatModelEntry.impact_level == "high").count()
        future_live_profiles = self.db.query(ConnectorProfile).filter(ConnectorProfile.mode == "future_live").count()
        emergency_stop_active = self._control_status() == ControlStatus.EMERGENCY_STOPPED
        return TelegramSafetySummary(
            readiness_status=readiness.status if readiness else None,
            checklist_status=checklist.status if checklist else None,
            security_review_status=security.overall_status if security else None,
            threat_critical_count=threat_critical_count,
            threat_high_count=threat_high_count,
            emergency_stop_active=emergency_stop_active,
            future_live_profiles=future_live_profiles,
        )

    def _control_status(self) -> str:
        config = self.db.scalar(select(StrategyConfig).where(StrategyConfig.config_key == "system_control_status"))
        if config is None:
            return ControlStatus.RUNNING
        return config.config_value
