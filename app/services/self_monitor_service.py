from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.enums import ControlStatus, HealthStatus, RiskSeverity
from app.models.evaluation import ConfigComparisonRun, EvaluationReport
from app.models.execution import ExecutionRequest
from app.models.market import Market
from app.models.paper import ApprovalEvent, PaperFill, PaperPosition
from app.models.position_lifecycle import PositionExitEvent, PositionLifecycleState
from app.models.replay import ReplayRun
from app.models.readiness import ReadinessReport
from app.models.risk import RiskEvent
from app.models.shadow import VirtualAccount, VirtualLedgerEntry
from app.models.shadow_runner import ShadowRunnerCycle, ShadowRunnerEvent, ShadowRunnerState
from app.models.safety_review import DeploymentChecklist, SecurityReviewReport
from app.models.strategy import StrategyConfig
from app.models.system import SystemHealthLog
from app.models.trade_signal import TradeSignal
from app.models.trader_selection import TraderRotationEvent, TraderSelectionState
from app.models.trader import Trader
from app.schemas.self_monitor import (
    RecentActivityItemResponse,
    RecentActivityResponse,
    SelfOverviewResponse,
    VirtualAccountSummaryResponse,
)
from app.services.portfolio_analytics_service import PortfolioAnalyticsService


class SelfMonitorService:
    """Compact self-use monitoring aggregation for API and Telegram surfaces."""

    SIGNAL_WINDOW = timedelta(days=1)

    def __init__(self, db: Session):
        self.db = db
        self.portfolio = PortfolioAnalyticsService(db)

    def get_overview(self) -> SelfOverviewResponse:
        now = datetime.now(UTC)
        control_status = self._control_status()
        health_status = self._current_health_status()
        recent_signals = list(
            self.db.scalars(
                select(TradeSignal)
                .where(TradeSignal.generated_at >= now - self.SIGNAL_WINDOW)
                .order_by(TradeSignal.generated_at.desc())
            ).all()
        )
        signal_counts = Counter(item.status for item in recent_signals)
        tracked_traders = self.db.scalar(
            select(func.count()).select_from(Trader).where(Trader.tracking_enabled.is_(True))
        ) or 0
        active_markets = self.db.scalar(select(func.count()).select_from(Market).where(Market.status == "active")) or 0
        portfolio_summary = self.portfolio.compute_portfolio_summary()
        recent_execution_issue_count = self.db.query(ExecutionRequest).filter(
            ExecutionRequest.created_at >= now - self.SIGNAL_WINDOW,
            ExecutionRequest.status.in_(["rejected", "failed"]),
        ).count()
        latest_readiness = self.db.scalar(select(ReadinessReport).order_by(ReadinessReport.generated_at.desc()))
        latest_security = self.db.scalar(select(SecurityReviewReport).order_by(SecurityReviewReport.generated_at.desc()))
        latest_checklist = self.db.scalar(select(DeploymentChecklist).order_by(DeploymentChecklist.generated_at.desc()))
        latest_replay = self.db.scalar(select(ReplayRun).order_by(ReplayRun.created_at.desc()))
        latest_evaluation = self.db.scalar(select(EvaluationReport).order_by(EvaluationReport.created_at.desc(), EvaluationReport.id.desc()))
        latest_config_comparison = self.db.scalar(
            select(ConfigComparisonRun).order_by(ConfigComparisonRun.created_at.desc(), ConfigComparisonRun.id.desc())
        )
        runner_state = self.db.scalar(select(ShadowRunnerState).order_by(ShadowRunnerState.created_at.desc()))
        latest_runner_cycle = None
        if runner_state is not None:
            latest_runner_cycle = self.db.scalar(
                select(ShadowRunnerCycle)
                .where(ShadowRunnerCycle.runner_state_id_ref == runner_state.id)
                .order_by(ShadowRunnerCycle.cycle_started_at.desc(), ShadowRunnerCycle.id.desc())
            )
        virtual_account = self._virtual_account_summary()
        active_trader_count = self.db.query(TraderSelectionState).filter(TraderSelectionState.state == "active").count()
        watchlist_trader_count = self.db.query(TraderSelectionState).filter(TraderSelectionState.state == "watchlist").count()
        legacy_position_count = self.db.query(PositionLifecycleState).filter(PositionLifecycleState.lifecycle_state == "legacy").count()
        recent_exit_policy_event_count = self.db.query(PositionExitEvent).filter(
            PositionExitEvent.created_at >= now - self.SIGNAL_WINDOW
        ).count()
        recent_forced_close_count = self.db.query(PositionLifecycleState).filter(
            PositionLifecycleState.lifecycle_state == "forced_closed",
            PositionLifecycleState.updated_at >= now - self.SIGNAL_WINDOW,
        ).count()
        recent_rotation_event_count = self.db.query(TraderRotationEvent).filter(
            TraderRotationEvent.created_at >= now - self.SIGNAL_WINDOW
        ).count()
        recent_issue_count = len(self.get_recent_activity(limit=6).items)
        requires_attention = any(
            [
                control_status == ControlStatus.EMERGENCY_STOPPED,
                health_status != HealthStatus.OK,
                recent_execution_issue_count > 0,
                latest_readiness is not None and latest_readiness.status in {"warning", "fail"},
                latest_security is not None and latest_security.overall_status in {"warning", "fail"},
                virtual_account is not None and virtual_account.is_halted,
            ]
        )
        return SelfOverviewResponse(
            system_health_status=health_status,
            control_status=control_status,
            tracked_traders=tracked_traders,
            active_markets=active_markets,
            recent_signal_total=len(recent_signals),
            recent_signal_status_counts=dict(signal_counts),
            open_position_count=portfolio_summary.open_position_count,
            total_realized_pnl=portfolio_summary.total_realized_pnl,
            total_unrealized_pnl=portfolio_summary.total_unrealized_pnl,
            recent_execution_issue_count=recent_execution_issue_count,
            latest_readiness_status=latest_readiness.status if latest_readiness else None,
            latest_security_review_status=latest_security.overall_status if latest_security else None,
            latest_checklist_status=latest_checklist.status if latest_checklist else None,
            latest_replay_status=latest_replay.status if latest_replay else None,
            latest_evaluation_status=latest_evaluation.status if latest_evaluation else None,
            latest_evaluation_type=latest_evaluation.report_type if latest_evaluation else None,
            best_recent_replay_pnl_pct=self._best_recent_replay_pnl_pct(),
            latest_config_comparison_hint=self._latest_config_comparison_hint(latest_config_comparison),
            shadow_runner_status=runner_state.status if runner_state else None,
            shadow_runner_last_heartbeat_at=runner_state.last_heartbeat_at if runner_state else None,
            shadow_runner_last_completed_cycle_at=runner_state.last_completed_cycle_at if runner_state else None,
            latest_runner_cycle_status=latest_runner_cycle.status if latest_runner_cycle else None,
            active_trader_count=active_trader_count,
            watchlist_trader_count=watchlist_trader_count,
            legacy_position_count=legacy_position_count,
            recent_exit_policy_event_count=recent_exit_policy_event_count,
            recent_forced_close_count=recent_forced_close_count,
            recent_rotation_event_count=recent_rotation_event_count,
            active_follow_set_changed_recently=recent_rotation_event_count > 0,
            recent_issue_count=recent_issue_count,
            requires_attention=requires_attention,
            virtual_account=virtual_account,
            last_updated_at=now,
        )

    def get_recent_activity(self, limit: int = 10) -> RecentActivityResponse:
        items: list[RecentActivityItemResponse] = []
        items.extend(self._signal_activity(limit))
        items.extend(self._execution_activity(limit))
        items.extend(self._paper_activity(limit))
        items.extend(self._control_activity())
        items.extend(self._readiness_activity(limit))
        items.extend(self._security_activity(limit))
        items.extend(self._health_activity(limit))
        items.extend(self._shadow_activity(limit))
        items.extend(self._position_lifecycle_activity(limit))
        items.extend(self._rotation_activity(limit))
        items.extend(self._replay_activity(limit))
        items.extend(self._evaluation_activity(limit))
        items.extend(self._runner_activity(limit))
        items = sorted(items, key=lambda item: item.created_at, reverse=True)[:limit]
        return RecentActivityResponse(items=items, total_items=len(items), last_updated_at=datetime.now(UTC))

    def _signal_activity(self, limit: int) -> list[RecentActivityItemResponse]:
        rows = list(self.db.scalars(select(ApprovalEvent).order_by(ApprovalEvent.created_at.desc()).limit(limit)).all())
        mapping = {
            "approved": ("signal", "approved", RiskSeverity.INFO, "有訊號通過審核"),
            "rejected": ("signal", "rejected", RiskSeverity.WARNING, "有訊號被拒絕"),
            "auto_skipped": ("signal", "auto_skipped", RiskSeverity.WARNING, "有訊號被自動跳過"),
            "expired": ("signal", "expired", RiskSeverity.INFO, "有訊號過期"),
        }
        items: list[RecentActivityItemResponse] = []
        for row in rows:
            source, event_type, severity, title = mapping.get(
                row.decision_type,
                ("signal", row.decision_type, RiskSeverity.INFO, "有訊號狀態更新"),
            )
            items.append(
                RecentActivityItemResponse(
                    source=source,
                    event_type=event_type,
                    severity=severity,
                    title=title,
                    detail=row.reason or "這筆訊號流程有新進度。",
                    reference_id=row.signal_id_ref,
                    created_at=row.created_at,
                )
            )
        return items

    def _execution_activity(self, limit: int) -> list[RecentActivityItemResponse]:
        rows = list(
            self.db.scalars(
                select(ExecutionRequest)
                .where(ExecutionRequest.status.in_(["rejected", "dry_run_completed", "stub_submitted", "failed"]))
                .order_by(ExecutionRequest.updated_at.desc())
                .limit(limit)
            ).all()
        )
        title_map = {
            "rejected": ("execution_rejected", RiskSeverity.WARNING, "有執行請求被擋下來"),
            "failed": ("execution_failed", RiskSeverity.CRITICAL, "有執行請求失敗"),
            "dry_run_completed": ("dry_run_completed", RiskSeverity.INFO, "有一筆 dry-run 跑完了"),
            "stub_submitted": ("stub_submitted", RiskSeverity.INFO, "有一筆 request 送進 stub 了"),
        }
        items: list[RecentActivityItemResponse] = []
        for row in rows:
            event_type, severity, title = title_map.get(row.status, (row.status, RiskSeverity.INFO, "執行請求有更新"))
            created_at = row.updated_at or row.created_at or datetime.now(UTC)
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=UTC)
            items.append(
                RecentActivityItemResponse(
                    source="execution",
                    event_type=event_type,
                    severity=severity,
                    title=title,
                    detail=row.failure_reason or f"request #{row.id} 目前是 {row.status}。",
                    reference_id=row.id,
                    created_at=created_at,
                )
            )
        return items

    def _paper_activity(self, limit: int) -> list[RecentActivityItemResponse]:
        rows = list(self.db.scalars(select(PaperFill).order_by(PaperFill.fill_time.desc()).limit(limit)).all())
        return [
            RecentActivityItemResponse(
                source="paper",
                event_type="paper_fill",
                severity=RiskSeverity.INFO,
                title="有 paper order 成交了",
                detail=f"數量 {fill.fill_quantity}，價格 {fill.fill_price}。",
                reference_id=fill.paper_order_id_ref,
                created_at=fill.fill_time if fill.fill_time.tzinfo else fill.fill_time.replace(tzinfo=UTC),
            )
            for fill in rows
        ]

    def _readiness_activity(self, limit: int) -> list[RecentActivityItemResponse]:
        rows = list(
            self.db.scalars(
                select(ReadinessReport).where(ReadinessReport.status.in_(["warning", "fail"])).order_by(ReadinessReport.generated_at.desc()).limit(limit)
            ).all()
        )
        return [
            RecentActivityItemResponse(
                source="readiness",
                event_type=f"readiness_{row.status}",
                severity=RiskSeverity.CRITICAL if row.status == "fail" else RiskSeverity.WARNING,
                title="readiness 狀態不算穩",
                detail=f"{row.report_name} 是 {row.status}。",
                reference_id=row.id,
                created_at=row.generated_at if row.generated_at.tzinfo else row.generated_at.replace(tzinfo=UTC),
            )
            for row in rows
        ]

    def _control_activity(self) -> list[RecentActivityItemResponse]:
        if self._control_status() != ControlStatus.EMERGENCY_STOPPED:
            return []
        config = self.db.scalar(select(StrategyConfig).where(StrategyConfig.config_key == "system_control_status"))
        created_at = datetime.now(UTC)
        if config is not None and config.updated_at is not None:
            created_at = config.updated_at if config.updated_at.tzinfo else config.updated_at.replace(tzinfo=UTC)
        return [
            RecentActivityItemResponse(
                source="control",
                event_type="emergency_stop_active",
                severity=RiskSeverity.CRITICAL,
                title="系統現在是緊急停止",
                detail="這不是背景資訊而已，現在就是要先看它。",
                reference_id=config.id if config else None,
                created_at=created_at,
            )
        ]

    def _security_activity(self, limit: int) -> list[RecentActivityItemResponse]:
        rows = list(
            self.db.scalars(
                select(SecurityReviewReport)
                .where(SecurityReviewReport.overall_status.in_(["warning", "fail"]))
                .order_by(SecurityReviewReport.generated_at.desc())
                .limit(limit)
            ).all()
        )
        return [
            RecentActivityItemResponse(
                source="security",
                event_type=f"security_review_{row.overall_status}",
                severity=RiskSeverity.CRITICAL if row.findings_critical > 0 or row.overall_status == "fail" else RiskSeverity.WARNING,
                title="安全檢查有新結果",
                detail=f"critical {row.findings_critical} / high {row.findings_high} / medium {row.findings_medium}",
                reference_id=row.id,
                created_at=row.generated_at if row.generated_at.tzinfo else row.generated_at.replace(tzinfo=UTC),
            )
            for row in rows
        ]

    def _health_activity(self, limit: int) -> list[RecentActivityItemResponse]:
        rows = list(
            self.db.scalars(
                select(SystemHealthLog)
                .where(SystemHealthLog.status.in_([HealthStatus.DEGRADED, HealthStatus.FAILED]))
                .order_by(SystemHealthLog.created_at.desc())
                .limit(limit)
            ).all()
        )
        return [
            RecentActivityItemResponse(
                source="system",
                event_type=f"system_health_{row.status}",
                severity=RiskSeverity.CRITICAL if row.status == HealthStatus.FAILED else RiskSeverity.WARNING,
                title="系統健康狀態有問題",
                detail=row.message,
                reference_id=row.id,
                created_at=row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=UTC),
            )
            for row in rows
        ]

    def _shadow_activity(self, limit: int) -> list[RecentActivityItemResponse]:
        rows = list(
            self.db.scalars(
                select(VirtualLedgerEntry)
                .where(VirtualLedgerEntry.entry_type.in_(["fill", "halt", "fee", "deposit"]))
                .order_by(VirtualLedgerEntry.created_at.desc())
                .limit(limit)
            ).all()
        )
        items: list[RecentActivityItemResponse] = []
        for row in rows:
            created_at = row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=UTC)
            if row.entry_type == "fill":
                items.append(
                    RecentActivityItemResponse(
                        source="shadow",
                        event_type="shadow_fill",
                        severity=RiskSeverity.INFO,
                        title="shadow mode 有新成交",
                        detail=f"虛擬資金變動 {row.amount:+.2f}，這筆已經記進 paper 帳了。",
                        reference_id=row.reference_id,
                        created_at=created_at,
                    )
                )
            elif row.entry_type == "halt":
                items.append(
                    RecentActivityItemResponse(
                        source="shadow",
                        event_type="shadow_halt",
                        severity=RiskSeverity.CRITICAL,
                        title="shadow account 被停下來了",
                        detail=row.metadata_json or "這不是背景事件，先看 halt 原因。",
                        reference_id=row.reference_id,
                        created_at=created_at,
                    )
                )
            elif row.entry_type == "fee":
                items.append(
                    RecentActivityItemResponse(
                        source="shadow",
                        event_type="shadow_fee",
                        severity=RiskSeverity.INFO,
                        title="shadow mode 剛記了一筆成本",
                        detail=f"這次費用變動 {row.amount:+.2f}。",
                        reference_id=row.reference_id,
                        created_at=created_at,
                    )
                )
            else:
                items.append(
                    RecentActivityItemResponse(
                        source="shadow",
                        event_type="shadow_deposit",
                        severity=RiskSeverity.INFO,
                        title="shadow account 有初始化或重設",
                        detail="虛擬資金基準剛更新。",
                        reference_id=row.reference_id,
                        created_at=created_at,
                    )
                )
        return items

    def _virtual_account_summary(self) -> VirtualAccountSummaryResponse | None:
        account = self.db.scalar(select(VirtualAccount).order_by(VirtualAccount.created_at.asc()))
        if account is None:
            return None
        return VirtualAccountSummaryResponse(
            id=account.id,
            name=account.name,
            cash_balance=account.cash_balance,
            reserved_balance=account.reserved_balance,
            equity=account.equity,
            realized_pnl=account.realized_pnl,
            unrealized_pnl=account.unrealized_pnl,
            max_drawdown_pct=account.max_drawdown_pct,
            daily_pnl=account.daily_pnl,
            is_halted=account.is_halted,
            halt_reason=account.halt_reason,
        )

    def _position_lifecycle_activity(self, limit: int) -> list[RecentActivityItemResponse]:
        rows = list(
            self.db.scalars(
                select(PositionExitEvent).order_by(PositionExitEvent.created_at.desc(), PositionExitEvent.id.desc()).limit(limit)
            ).all()
        )
        items: list[RecentActivityItemResponse] = []
        for row in rows:
            created_at = row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=UTC)
            severity = RiskSeverity.INFO
            title = "legacy position 有新進度"
            if row.event_type in {"close_triggered", "shadow_closed"}:
                severity = RiskSeverity.WARNING
                title = "legacy position 觸發 exit policy"
            if row.event_type == "forced_close_skipped":
                severity = RiskSeverity.WARNING
                title = "有筆 legacy position 想關但現在關不掉"
            items.append(
                RecentActivityItemResponse(
                    source="position_lifecycle",
                    event_type=row.event_type,
                    severity=severity,
                    title=title,
                    detail=row.reason,
                    reference_id=row.paper_position_id_ref,
                    created_at=created_at,
                )
            )
        return items

    def _evaluation_activity(self, limit: int) -> list[RecentActivityItemResponse]:
        reports = list(
            self.db.scalars(
                select(EvaluationReport)
                .order_by(EvaluationReport.created_at.desc(), EvaluationReport.id.desc())
                .limit(limit)
            ).all()
        )
        comparisons = list(
            self.db.scalars(
                select(ConfigComparisonRun)
                .order_by(ConfigComparisonRun.created_at.desc(), ConfigComparisonRun.id.desc())
                .limit(limit)
            ).all()
        )
        items: list[RecentActivityItemResponse] = []
        for report in reports:
            created_at = report.created_at if report.created_at.tzinfo else report.created_at.replace(tzinfo=UTC)
            items.append(
                RecentActivityItemResponse(
                    source="evaluation",
                    event_type=report.report_type,
                    severity=RiskSeverity.INFO if report.status == "completed" else RiskSeverity.WARNING,
                    title="有新的 strategy 評估摘要",
                    detail=f"{report.name} 已經整理好了，可以拿來比設定。",
                    reference_id=report.id,
                    created_at=created_at,
                )
            )
        for comparison in comparisons:
            payload = self._loads(comparison.comparison_summary_json)
            hint = payload.get("recommendation_hint", "有新的 baseline vs candidate 結果。")
            created_at = comparison.created_at if comparison.created_at.tzinfo else comparison.created_at.replace(tzinfo=UTC)
            items.append(
                RecentActivityItemResponse(
                    source="evaluation",
                    event_type="config_comparison",
                    severity=RiskSeverity.INFO,
                    title="有新的 config comparison",
                    detail=str(hint),
                    reference_id=comparison.id,
                    created_at=created_at,
                )
            )
        return items

    def _best_recent_replay_pnl_pct(self) -> float | None:
        rows = list(
            self.db.scalars(
                select(ReplayRun)
                .where(ReplayRun.result_summary_json.is_not(None))
                .order_by(ReplayRun.created_at.desc(), ReplayRun.id.desc())
                .limit(5)
            ).all()
        )
        values: list[float] = []
        for row in rows:
            payload = self._loads(row.result_summary_json)
            final_equity = payload.get("final_equity")
            if not isinstance(final_equity, (int, float)):
                continue
            starting_capital = self._loads(row.profile_config_json).get("starting_capital_override")
            if not isinstance(starting_capital, (int, float)) or starting_capital <= 0:
                account = self.db.scalar(select(VirtualAccount).order_by(VirtualAccount.created_at.asc()))
                starting_capital = account.starting_capital if account is not None else 0.0
            if starting_capital > 0:
                values.append((float(final_equity) - float(starting_capital)) / float(starting_capital))
        if not values:
            return None
        return round(max(values), 6)

    def _latest_config_comparison_hint(self, row: ConfigComparisonRun | None) -> str | None:
        if row is None:
            return None
        payload = self._loads(row.comparison_summary_json)
        hint = payload.get("recommendation_hint")
        return str(hint) if hint else None

    def _loads(self, value: str | None) -> dict[str, object]:
        if not value:
            return {}
        try:
            return json.loads(value)
        except Exception:
            return {}

    def _rotation_activity(self, limit: int) -> list[RecentActivityItemResponse]:
        rows = list(
            self.db.scalars(select(TraderRotationEvent).order_by(TraderRotationEvent.created_at.desc()).limit(limit)).all()
        )
        items: list[RecentActivityItemResponse] = []
        for row in rows:
            severity = RiskSeverity.INFO
            if row.new_state == "disabled":
                severity = RiskSeverity.WARNING
            elif row.new_state == "active":
                severity = RiskSeverity.INFO
            created_at = row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=UTC)
            items.append(
                RecentActivityItemResponse(
                    source="selection",
                    event_type=f"rotation_{row.trigger_type}",
                    severity=severity,
                    title=f"Trader #{row.trader_id_ref} 狀態改成 {row.new_state}",
                    detail=row.reason,
                    reference_id=row.trader_id_ref,
                    created_at=created_at,
                )
            )
        return items

    def _replay_activity(self, limit: int) -> list[RecentActivityItemResponse]:
        rows = list(self.db.scalars(select(ReplayRun).order_by(ReplayRun.created_at.desc()).limit(limit)).all())
        items: list[RecentActivityItemResponse] = []
        for row in rows:
            created_at = row.finished_at or row.started_at or row.created_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=UTC)
            severity = RiskSeverity.INFO
            if row.status in {"failed", "halted"}:
                severity = RiskSeverity.WARNING
            items.append(
                RecentActivityItemResponse(
                    source="replay",
                    event_type=f"replay_{row.status}",
                    severity=severity,
                    title=f"Replay #{row.id} 目前是 {row.status}",
                    detail=row.name,
                    reference_id=row.id,
                    created_at=created_at,
                )
            )
        return items

    def _runner_activity(self, limit: int) -> list[RecentActivityItemResponse]:
        rows = list(
            self.db.scalars(
                select(ShadowRunnerEvent).order_by(ShadowRunnerEvent.event_time.desc(), ShadowRunnerEvent.id.desc()).limit(limit)
            ).all()
        )
        return [
            RecentActivityItemResponse(
                source="runner",
                event_type=row.event_type,
                severity=row.severity,
                title="shadow runner 有新狀態",
                detail=row.message,
                reference_id=row.id,
                created_at=row.event_time if row.event_time.tzinfo else row.event_time.replace(tzinfo=UTC),
            )
            for row in rows
        ]

    def _current_health_status(self) -> str:
        latest = self.db.scalar(select(SystemHealthLog).order_by(SystemHealthLog.created_at.desc()))
        if latest is not None:
            return latest.status
        try:
            self.db.execute(text("SELECT 1"))
        except Exception:
            return HealthStatus.FAILED
        return HealthStatus.OK

    def _control_status(self) -> str:
        config = self.db.scalar(select(StrategyConfig).where(StrategyConfig.config_key == "system_control_status"))
        if config is None:
            return ControlStatus.RUNNING
        return config.config_value
