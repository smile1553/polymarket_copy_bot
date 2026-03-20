from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import ControlStatus, HealthStatus, RiskSeverity
from app.models.execution import ExecutionRequest
from app.models.shadow_runner import ShadowRunnerEvent, ShadowRunnerState
from app.models.strategy import StrategyConfig
from app.models.system import SystemHealthLog
from app.models.safety_review import SecurityReviewReport
from app.services.execution.execution_service import ExecutionService


@dataclass(slots=True)
class NotificationEvent:
    event_type: str
    severity: str
    dedupe_key: str
    title: str
    message: str
    context: dict[str, object] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    cooldown_seconds: int = 0
    one_shot: bool = False


class NotificationRulesEngine:
    """Determines which high-priority monitoring events deserve a Telegram alert."""

    def __init__(self, db: Session):
        self.db = db
        self.execution = ExecutionService(db)

    def collect_priority_events(self) -> list[NotificationEvent]:
        events: list[NotificationEvent] = []
        events.extend(self._system_health_events())
        events.extend(self._execution_rejected_events())
        events.extend(self._security_review_events())
        events.extend(self._connector_health_events())
        events.extend(self._runner_events())
        emergency = self._emergency_stop_event()
        if emergency is not None:
            events.append(emergency)
        return events

    def _system_health_events(self) -> list[NotificationEvent]:
        latest = self.db.scalar(select(SystemHealthLog).order_by(SystemHealthLog.created_at.desc()))
        if latest is None or latest.status == HealthStatus.OK:
            return []
        severity = RiskSeverity.CRITICAL if latest.status == HealthStatus.FAILED else RiskSeverity.WARNING
        return [
            NotificationEvent(
                event_type="system_health_not_ok",
                severity=severity,
                dedupe_key=f"system_health:{latest.status}",
                title="系統健康狀態不對",
                message=latest.message,
                context={"status": latest.status},
                created_at=latest.created_at if latest.created_at else datetime.now(UTC),
                cooldown_seconds=1800,
            )
        ]

    def _execution_rejected_events(self) -> list[NotificationEvent]:
        rows = list(
            self.db.scalars(
                select(ExecutionRequest)
                .where(ExecutionRequest.status == "rejected")
                .order_by(ExecutionRequest.created_at.desc())
                .limit(10)
            ).all()
        )
        return [
            NotificationEvent(
                event_type="execution_request_rejected",
                severity=RiskSeverity.WARNING,
                dedupe_key=f"execution_rejected:{item.id}",
                title="有執行請求被擋下來",
                message=item.failure_reason or f"execution request #{item.id} 沒有過前置檢查。",
                context={"execution_request_id": item.id},
                created_at=item.created_at if item.created_at else datetime.now(UTC),
                one_shot=True,
            )
            for item in rows
        ]

    def _security_review_events(self) -> list[NotificationEvent]:
        latest = self.db.scalar(select(SecurityReviewReport).order_by(SecurityReviewReport.generated_at.desc()))
        if latest is None or latest.findings_critical <= 0:
            return []
        return [
            NotificationEvent(
                event_type="security_review_critical",
                severity=RiskSeverity.CRITICAL,
                dedupe_key=f"security_review_critical:{latest.id}",
                title="安全檢查出現 critical finding",
                message=(
                    f"最新 security review 有 {latest.findings_critical} 個 critical，"
                    f"high {latest.findings_high}。"
                ),
                context={"security_review_report_id": latest.id},
                created_at=latest.generated_at,
                one_shot=True,
            )
        ]

    def _connector_health_events(self) -> list[NotificationEvent]:
        events: list[NotificationEvent] = []
        for health in self.execution.connector_health():
            if health.ok:
                continue
            events.append(
                NotificationEvent(
                    event_type="connector_health_not_ok",
                    severity=RiskSeverity.CRITICAL,
                    dedupe_key=f"connector_health:{health.venue_name}:not_ok",
                    title="connector 健康狀態有問題",
                    message=health.message,
                    context={"venue_name": health.venue_name},
                    cooldown_seconds=1800,
                )
            )
        return events

    def _emergency_stop_event(self) -> NotificationEvent | None:
        control = self.db.scalar(select(StrategyConfig).where(StrategyConfig.config_key == "system_control_status"))
        if control is None or control.config_value != ControlStatus.EMERGENCY_STOPPED:
            return None
        return NotificationEvent(
            event_type="emergency_stop_active",
            severity=RiskSeverity.CRITICAL,
            dedupe_key="emergency_stop:active",
            title="系統目前是緊急停止",
            message="這通常代表有事需要你親自看一下，不建議放著。",
            context={"control_status": control.config_value},
            cooldown_seconds=3600,
        )

    def _runner_events(self) -> list[NotificationEvent]:
        latest_state = self.db.scalar(select(ShadowRunnerState).order_by(ShadowRunnerState.updated_at.desc()))
        latest_event = self.db.scalar(
            select(ShadowRunnerEvent).order_by(ShadowRunnerEvent.event_time.desc(), ShadowRunnerEvent.id.desc())
        )
        events: list[NotificationEvent] = []
        if latest_state is not None and latest_state.status in {"error", "halted"}:
            events.append(
                NotificationEvent(
                    event_type="shadow_runner_state_problem",
                    severity=RiskSeverity.CRITICAL if latest_state.status == "halted" else RiskSeverity.WARNING,
                    dedupe_key=f"shadow_runner_state:{latest_state.status}",
                    title="shadow runner 狀態不對",
                    message=latest_state.last_error_message or f"runner 目前是 {latest_state.status}。",
                    context={"runner_status": latest_state.status},
                    cooldown_seconds=1800,
                )
            )
        if latest_event is not None and latest_event.severity in {RiskSeverity.WARNING, RiskSeverity.CRITICAL}:
            events.append(
                NotificationEvent(
                    event_type="shadow_runner_event_problem",
                    severity=latest_event.severity,
                    dedupe_key=f"shadow_runner_event:{latest_event.id}",
                    title="shadow runner 剛剛有警告",
                    message=latest_event.message,
                    context={"runner_event_id": latest_event.id},
                    created_at=latest_event.event_time,
                    one_shot=True,
                )
            )
        return events
