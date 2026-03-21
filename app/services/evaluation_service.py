from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, datetime
from statistics import fmean
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import EvaluationReportStatus, EvaluationReportType
from app.models.evaluation import EvaluationMetric, EvaluationReport
from app.models.paper import PaperFill, PaperOrder, PaperPosition
from app.models.position_lifecycle import PositionExitEvent, PositionLifecycleState
from app.models.replay import ReplayEvent, ReplayResult, ReplayRun
from app.models.risk import RiskEvent
from app.models.shadow import VirtualAccount, VirtualAccountSnapshot, VirtualLedgerEntry
from app.models.trader import Trader, TraderTrade
from app.models.trader_selection import TraderRotationEvent
from app.schemas.shadow import (
    CompareReplayRunsRequest,
    EvaluationLatestResponse,
    EvaluationMetricResponse,
    EvaluationReportDetailResponse,
    EvaluationReportResponse,
    ReplayEvaluationSummaryRequest,
    ShadowPeriodSummaryRequest,
)


class EvaluationService:
    """Deterministic comparison and tuning summaries over replay and live shadow artifacts."""

    def __init__(self, db: Session):
        self.db = db

    def summarize_replay_run(self, payload: ReplayEvaluationSummaryRequest) -> EvaluationReportDetailResponse:
        run = self.db.get(ReplayRun, payload.replay_run_id)
        if run is None:
            raise ValueError("Replay run not found.")
        summary = self.compute_replay_summary(run.id)
        report = self._persist_report(
            name=payload.name or f"Replay Summary #{run.id}",
            report_type=EvaluationReportType.STRATEGY_SNAPSHOT,
            subject_type="replay_run",
            subject_ids=[run.id],
            from_time=run.from_time,
            to_time=run.to_time,
            summary=summary,
            notes=payload.notes,
        )
        return self.get_report(report.id)  # type: ignore[return-value]

    def summarize_shadow_period(self, payload: ShadowPeriodSummaryRequest) -> EvaluationReportDetailResponse:
        summary = self.compute_shadow_period_summary(payload.from_time, payload.to_time)
        report = self._persist_report(
            name=payload.name or f"Shadow Summary {payload.from_time.date()}",
            report_type=EvaluationReportType.SHADOW_PERIOD_SUMMARY,
            subject_type="shadow_period",
            subject_ids=[],
            from_time=payload.from_time,
            to_time=payload.to_time,
            summary=summary,
            notes=payload.notes,
        )
        return self.get_report(report.id)  # type: ignore[return-value]

    def compare_replay_runs(self, payload: CompareReplayRunsRequest) -> EvaluationReportDetailResponse:
        runs = [self.db.get(ReplayRun, run_id) for run_id in payload.replay_run_ids]
        missing = [run_id for run_id, run in zip(payload.replay_run_ids, runs, strict=True) if run is None]
        if missing:
            raise ValueError(f"Replay runs not found: {missing}")
        subjects = [self.compute_replay_summary(run.id) for run in runs if run is not None]
        best_by_pnl = max(subjects, key=lambda item: item["metrics"]["pnl_pct"])
        lowest_drawdown = min(subjects, key=lambda item: item["metrics"]["max_drawdown_pct"])
        most_stable = min(
            subjects,
            key=lambda item: (
                item["metrics"]["max_drawdown_pct"],
                item["metrics"]["total_risk_rejections"],
                item["metrics"]["active_trader_churn"],
            ),
        )
        summary = {
            "subjects": subjects,
            "best_by": {
                "pnl_pct": {"run_id": best_by_pnl["subject_id"], "value": best_by_pnl["metrics"]["pnl_pct"]},
                "lowest_drawdown": {"run_id": lowest_drawdown["subject_id"], "value": lowest_drawdown["metrics"]["max_drawdown_pct"]},
                "most_stable": {"run_id": most_stable["subject_id"], "value": most_stable["metrics"]["max_drawdown_pct"]},
            },
            "recommendation_hint": (
                f"如果你只看報酬，replay #{best_by_pnl['subject_id']} 比較好；"
                f"如果你比較在意穩定度，replay #{lowest_drawdown['subject_id']} 比較站得住。"
            ),
        }
        from_time = min(run.from_time for run in runs if run is not None)
        to_time = max(run.to_time for run in runs if run is not None)
        report = self._persist_report(
            name=payload.name or "Replay Comparison",
            report_type=EvaluationReportType.REPLAY_COMPARISON,
            subject_type="replay_run",
            subject_ids=payload.replay_run_ids,
            from_time=from_time,
            to_time=to_time,
            summary=summary,
            notes=payload.notes,
        )
        return self.get_report(report.id)  # type: ignore[return-value]

    def compute_replay_summary(self, replay_run_id: int) -> dict[str, Any]:
        run = self.db.get(ReplayRun, replay_run_id)
        if run is None:
            raise ValueError("Replay run not found.")
        result = self.db.scalar(
            select(ReplayResult)
            .where(ReplayResult.replay_run_id_ref == run.id)
            .order_by(ReplayResult.created_at.desc(), ReplayResult.id.desc())
        )
        if result is None:
            raise ValueError("Replay result not found.")
        trade_ids = self._followed_trade_ids_for_replay(run.id)
        trader_contributions = self._trader_contributions(trade_ids)
        snapshots = self._snapshots_between(run.started_at, run.finished_at)
        starting_equity = self._starting_equity_from_run(run, snapshots)
        persisted = self._loads_dict(result.result_json)
        metrics = {
            "final_equity": round(result.final_equity, 6),
            "realized_pnl": round(result.realized_pnl, 6),
            "unrealized_pnl": round(result.unrealized_pnl, 6),
            "pnl_pct": round(self._pct(result.final_equity - starting_equity, starting_equity), 6),
            "max_drawdown_pct": round(result.max_drawdown_pct, 6),
            "win_rate": round(self._win_rate_for_trade_ids(trade_ids), 6),
            "total_followed_trades": result.total_followed_trades,
            "total_skipped_trades": result.total_skipped_trades,
            "total_risk_rejections": result.total_rejected_by_risk,
            "total_rotation_events": result.total_rotation_events,
            "average_position_size": round(self._average_order_amount_for_replay(run.id), 6),
            "average_exposure": round(self._average_exposure_from_snapshots(snapshots), 6),
            "halt_triggered_count": 1 if result.halt_triggered else 0,
            "active_trader_churn": round(self._active_trader_churn_between(run.started_at, run.finished_at), 6),
            "active_follow_pnl": round(float(persisted.get("active_follow_pnl", 0.0)), 6),
            "legacy_position_pnl": round(float(persisted.get("legacy_position_pnl", 0.0)), 6),
            "legacy_position_count": round(float(persisted.get("legacy_position_count", 0.0)), 6),
            "forced_close_count": round(float(persisted.get("forced_close_count", 0.0)), 6),
            "legacy_hold_count": round(float(persisted.get("legacy_hold_count", 0.0)), 6),
        }
        return {
            "subject_id": run.id,
            "subject_label": run.name,
            "subject_type": "replay_run",
            "metrics": metrics,
            "top_contributing_traders": trader_contributions["top"],
            "worst_contributing_traders": trader_contributions["worst"],
            "recommendation_hint": self._recommendation_hint(metrics),
        }

    def compute_shadow_period_summary(self, from_time: datetime, to_time: datetime) -> dict[str, Any]:
        snapshots = self._snapshots_between(from_time, to_time)
        account = self.db.scalar(select(VirtualAccount).order_by(VirtualAccount.created_at.asc()))
        last_snapshot = snapshots[-1] if snapshots else None
        first_snapshot = snapshots[0] if snapshots else None
        fills = list(
            self.db.scalars(
                select(PaperFill)
                .where(PaperFill.fill_time >= from_time, PaperFill.fill_time <= to_time)
                .order_by(PaperFill.fill_time.asc(), PaperFill.id.asc())
            ).all()
        )
        trade_ids = self._followed_trade_ids_for_shadow_period(from_time, to_time)
        trader_contributions = self._trader_contributions(trade_ids)
        candidate_trade_count = self.db.query(TraderTrade).filter(TraderTrade.executed_at >= from_time, TraderTrade.executed_at <= to_time).count()
        halt_entries = self.db.query(VirtualLedgerEntry).filter(
            VirtualLedgerEntry.entry_type == "halt",
            VirtualLedgerEntry.created_at >= from_time,
            VirtualLedgerEntry.created_at <= to_time,
        ).count()
        lifecycle_metrics = self._lifecycle_metrics_between(from_time, to_time)
        metrics = {
            "final_equity": round(last_snapshot.equity if last_snapshot else (account.equity if account else 0.0), 6),
            "realized_pnl": round(last_snapshot.realized_pnl if last_snapshot else (account.realized_pnl if account else 0.0), 6),
            "unrealized_pnl": round(last_snapshot.unrealized_pnl if last_snapshot else (account.unrealized_pnl if account else 0.0), 6),
            "pnl_pct": round(
                self._pct(
                    (last_snapshot.equity if last_snapshot else (account.equity if account else 0.0))
                    - (first_snapshot.equity if first_snapshot else (account.starting_capital if account else 0.0)),
                    first_snapshot.equity if first_snapshot else (account.starting_capital if account else 0.0),
                ),
                6,
            ),
            "max_drawdown_pct": round(max((item.drawdown_pct for item in snapshots), default=0.0), 6),
            "win_rate": round(self._win_rate_for_trade_ids(trade_ids), 6),
            "total_followed_trades": len(fills),
            "total_skipped_trades": max(candidate_trade_count - len(fills), 0),
            "total_risk_rejections": self.db.query(RiskEvent).filter(RiskEvent.created_at >= from_time, RiskEvent.created_at <= to_time).count(),
            "total_rotation_events": self.db.query(TraderRotationEvent).filter(
                TraderRotationEvent.created_at >= from_time,
                TraderRotationEvent.created_at <= to_time,
            ).count(),
            "average_position_size": round(self._average_order_amount_between(from_time, to_time), 6),
            "average_exposure": round(self._average_exposure_from_snapshots(snapshots), 6),
            "halt_triggered_count": halt_entries,
            "active_trader_churn": round(self._active_trader_churn_between(from_time, to_time), 6),
            **lifecycle_metrics,
        }
        return {
            "subject_id": None,
            "subject_label": f"shadow:{from_time.isoformat()}->{to_time.isoformat()}",
            "subject_type": "shadow_period",
            "metrics": metrics,
            "top_contributing_traders": trader_contributions["top"],
            "worst_contributing_traders": trader_contributions["worst"],
            "recommendation_hint": self._recommendation_hint(metrics),
        }

    def list_reports(self) -> list[EvaluationReportResponse]:
        rows = list(self.db.scalars(select(EvaluationReport).order_by(EvaluationReport.created_at.desc(), EvaluationReport.id.desc())).all())
        return [self._to_report_response(item) for item in rows]

    def get_report(self, report_id: int) -> EvaluationReportDetailResponse | None:
        report = self.db.get(EvaluationReport, report_id)
        if report is None:
            return None
        return self._to_report_detail_response(report)

    def latest(self) -> EvaluationLatestResponse:
        latest_report = self.db.scalar(select(EvaluationReport).order_by(EvaluationReport.created_at.desc(), EvaluationReport.id.desc()))
        from app.services.config_comparison_service import ConfigComparisonService

        latest_comparison = ConfigComparisonService(self.db).latest()
        return EvaluationLatestResponse(
            latest_report=self._to_report_response(latest_report) if latest_report else None,
            latest_config_comparison=latest_comparison,
        )

    def _persist_report(
        self,
        *,
        name: str,
        report_type: str,
        subject_type: str | None,
        subject_ids: list[int] | list[str],
        from_time: datetime | None,
        to_time: datetime | None,
        summary: dict[str, Any],
        notes: str | None,
    ) -> EvaluationReport:
        report = EvaluationReport(
            name=name,
            report_type=report_type,
            status=EvaluationReportStatus.COMPLETED,
            from_time=from_time,
            to_time=to_time,
            subject_type=subject_type,
            subject_ids_json=json.dumps(subject_ids),
            summary_json=json.dumps(summary),
            notes=notes,
        )
        self.db.add(report)
        self.db.flush()
        for metric_name, metric_value in self._metric_rows_from_summary(summary):
            self.db.add(
                EvaluationMetric(
                    evaluation_report_id_ref=report.id,
                    metric_name=metric_name,
                    metric_value=metric_value,
                )
            )
        self.db.commit()
        self.db.refresh(report)
        return report

    def _metric_rows_from_summary(self, summary: dict[str, Any]) -> list[tuple[str, float]]:
        if "metrics" in summary:
            return [(name, float(value)) for name, value in summary["metrics"].items() if isinstance(value, (int, float))]
        subjects = summary.get("subjects", [])
        if not subjects:
            return []
        aggregate: dict[str, list[float]] = defaultdict(list)
        for subject in subjects:
            for name, value in subject.get("metrics", {}).items():
                if isinstance(value, (int, float)):
                    aggregate[name].append(float(value))
        return [(name, round(fmean(values), 6)) for name, values in aggregate.items() if values]

    def _followed_trade_ids_for_replay(self, replay_run_id: int) -> list[int]:
        rows = list(
            self.db.scalars(
                select(ReplayEvent)
                .where(ReplayEvent.replay_run_id_ref == replay_run_id, ReplayEvent.event_type == "trade_followed")
                .order_by(ReplayEvent.event_time.asc(), ReplayEvent.id.asc())
            ).all()
        )
        return [item.source_id for item in rows if item.source_id is not None]

    def _followed_trade_ids_for_shadow_period(self, from_time: datetime, to_time: datetime) -> list[int]:
        rows = list(
            self.db.scalars(
                select(VirtualLedgerEntry)
                .where(
                    VirtualLedgerEntry.entry_type == "fill",
                    VirtualLedgerEntry.created_at >= from_time,
                    VirtualLedgerEntry.created_at <= to_time,
                )
                .order_by(VirtualLedgerEntry.created_at.asc(), VirtualLedgerEntry.id.asc())
            ).all()
        )
        trade_ids: list[int] = []
        for row in rows:
            payload = self._loads_dict(row.metadata_json)
            trade_id = payload.get("trade_id")
            if isinstance(trade_id, int):
                trade_ids.append(trade_id)
        return trade_ids

    def _trader_contributions(self, trade_ids: list[int]) -> dict[str, list[dict[str, Any]]]:
        if not trade_ids:
            return {"top": [], "worst": []}
        trades = list(self.db.scalars(select(TraderTrade).where(TraderTrade.id.in_(trade_ids))).all())
        trader_names = {
            trader.id: trader.display_name
            for trader in self.db.scalars(select(Trader).where(Trader.id.in_({item.trader_id for item in trades}))).all()
        }
        contributions: dict[int, dict[str, Any]] = defaultdict(lambda: {"pnl_contribution": 0.0, "trade_count": 0, "wins": 0})
        for trade in trades:
            row = contributions[trade.trader_id]
            row["pnl_contribution"] += float(trade.realized_pnl or 0.0)
            row["trade_count"] += 1
            if (trade.realized_pnl or 0.0) > 0:
                row["wins"] += 1
        normalized = [
            {
                "trader_id": trader_id,
                "display_name": trader_names.get(trader_id, f"Trader #{trader_id}"),
                "pnl_contribution": round(values["pnl_contribution"], 6),
                "trade_count": values["trade_count"],
                "win_rate": round(values["wins"] / values["trade_count"], 6) if values["trade_count"] else 0.0,
            }
            for trader_id, values in contributions.items()
        ]
        normalized.sort(key=lambda item: item["pnl_contribution"], reverse=True)
        return {"top": normalized[:3], "worst": list(sorted(normalized, key=lambda item: item["pnl_contribution"]))[:3]}

    def _win_rate_for_trade_ids(self, trade_ids: list[int]) -> float:
        if not trade_ids:
            return 0.0
        trades = list(self.db.scalars(select(TraderTrade).where(TraderTrade.id.in_(trade_ids))).all())
        if not trades:
            return 0.0
        wins = sum(1 for trade in trades if (trade.realized_pnl or 0.0) > 0)
        return wins / len(trades)

    def _average_order_amount_for_replay(self, replay_run_id: int) -> float:
        rows = list(
            self.db.scalars(
                select(ReplayEvent)
                .where(ReplayEvent.replay_run_id_ref == replay_run_id, ReplayEvent.event_type == "trade_followed")
                .order_by(ReplayEvent.event_time.asc(), ReplayEvent.id.asc())
            ).all()
        )
        amounts = []
        for row in rows:
            payload = self._loads(row.payload_json)
            value = payload.get("order_amount")
            if isinstance(value, (int, float)):
                amounts.append(float(value))
        return fmean(amounts) if amounts else 0.0

    def _average_order_amount_between(self, from_time: datetime, to_time: datetime) -> float:
        orders = list(
            self.db.scalars(
                select(PaperOrder)
                .where(PaperOrder.created_at >= from_time, PaperOrder.created_at <= to_time)
                .order_by(PaperOrder.created_at.asc(), PaperOrder.id.asc())
            ).all()
        )
        notionals = [
            float(order.requested_price or 0.0) * float(order.requested_quantity or 0.0)
            for order in orders
            if order.requested_price is not None and order.requested_quantity is not None
        ]
        return fmean(notionals) if notionals else 0.0

    def _snapshots_between(self, from_time: datetime | None, to_time: datetime | None) -> list[VirtualAccountSnapshot]:
        if from_time is None or to_time is None:
            return []
        return list(
            self.db.scalars(
                select(VirtualAccountSnapshot)
                .where(VirtualAccountSnapshot.snapshot_time >= from_time, VirtualAccountSnapshot.snapshot_time <= to_time)
                .order_by(VirtualAccountSnapshot.snapshot_time.asc(), VirtualAccountSnapshot.id.asc())
            ).all()
        )

    def _starting_equity_from_run(self, run: ReplayRun, snapshots: list[VirtualAccountSnapshot]) -> float:
        if snapshots:
            return float(snapshots[0].equity)
        config = self._loads_dict(run.profile_config_json)
        value = config.get("starting_capital_override")
        if isinstance(value, (int, float)) and value > 0:
            return float(value)
        account = self.db.scalar(select(VirtualAccount).order_by(VirtualAccount.created_at.asc()))
        return float(account.starting_capital) if account is not None else 0.0

    def _average_exposure_from_snapshots(self, snapshots: list[VirtualAccountSnapshot]) -> float:
        exposures = [max(snapshot.equity - snapshot.cash_balance, 0.0) for snapshot in snapshots]
        return fmean(exposures) if exposures else 0.0

    def _active_trader_churn_between(self, from_time: datetime | None, to_time: datetime | None) -> float:
        if from_time is None or to_time is None:
            return 0.0
        trader_ids = list(
            self.db.scalars(
                select(TraderRotationEvent.trader_id_ref)
                .where(TraderRotationEvent.created_at >= from_time, TraderRotationEvent.created_at <= to_time)
            ).all()
        )
        return float(len(set(trader_ids)))

    def _lifecycle_metrics_between(self, from_time: datetime, to_time: datetime) -> dict[str, float]:
        rows = list(
            self.db.scalars(
                select(PositionLifecycleState).where(
                    PositionLifecycleState.created_at <= to_time,
                    PositionLifecycleState.updated_at >= from_time,
                )
            ).all()
        )
        active_follow_pnl = 0.0
        legacy_position_pnl = 0.0
        legacy_position_count = 0
        for state in rows:
            position = self.db.get(PaperPosition, state.paper_position_id_ref)
            total_pnl = float((position.realized_pnl + position.unrealized_pnl) if position is not None else 0.0)
            if state.lifecycle_state == "active_follow":
                active_follow_pnl += total_pnl
            else:
                legacy_position_pnl += total_pnl
            if state.lifecycle_state == "legacy":
                legacy_position_count += 1
        forced_close_count = self.db.query(PositionLifecycleState).filter(
            PositionLifecycleState.lifecycle_state == "forced_closed",
            PositionLifecycleState.updated_at >= from_time,
            PositionLifecycleState.updated_at <= to_time,
        ).count()
        legacy_hold_count = self.db.query(PositionLifecycleState).filter(
            PositionLifecycleState.lifecycle_state == "legacy",
            PositionLifecycleState.updated_at >= from_time,
            PositionLifecycleState.updated_at <= to_time,
        ).count()
        return {
            "active_follow_pnl": round(active_follow_pnl, 6),
            "legacy_position_pnl": round(legacy_position_pnl, 6),
            "legacy_position_count": float(legacy_position_count),
            "forced_close_count": float(forced_close_count),
            "legacy_hold_count": float(legacy_hold_count),
        }

    def _pct(self, numerator: float, denominator: float) -> float:
        if denominator <= 0:
            return 0.0
        return numerator / denominator

    def _recommendation_hint(self, metrics: dict[str, float]) -> str:
        if metrics["halt_triggered_count"] > 0:
            return "這組設定有觸發 halt，先別把它當穩定解。"
        if metrics["pnl_pct"] > 0 and metrics["max_drawdown_pct"] < 0.15:
            return "這組看起來報酬和回撤都還算能接受。"
        if metrics["pnl_pct"] > 0:
            return "有賺，但回撤不算小，別只看 pnl。"
        if metrics["total_risk_rejections"] > 0:
            return "這組表現不強，而且還常撞到風控。"
        return "目前看起來沒有特別漂亮，先當保守候選。"

    def _to_report_response(self, report: EvaluationReport) -> EvaluationReportResponse:
        return EvaluationReportResponse(
            id=report.id,
            name=report.name,
            report_type=report.report_type,
            status=report.status,
            from_time=report.from_time,
            to_time=report.to_time,
            subject_type=report.subject_type,
            subject_ids=self._loads_list(report.subject_ids_json),
            summary=self._loads_dict(report.summary_json),
            notes=report.notes,
            created_at=report.created_at,
            updated_at=report.updated_at,
        )

    def _to_report_detail_response(self, report: EvaluationReport) -> EvaluationReportDetailResponse:
        metrics = list(
            self.db.scalars(
                select(EvaluationMetric)
                .where(EvaluationMetric.evaluation_report_id_ref == report.id)
                .order_by(EvaluationMetric.metric_name.asc(), EvaluationMetric.id.asc())
            ).all()
        )
        return EvaluationReportDetailResponse(
            **self._to_report_response(report).model_dump(),
            metrics=[
                EvaluationMetricResponse(
                    id=item.id,
                    metric_name=item.metric_name,
                    metric_value=item.metric_value,
                    metric_json=self._loads_dict(item.metric_json) or None,
                    created_at=item.created_at,
                )
                for item in metrics
            ],
        )

    def _loads(self, value: str | None) -> Any:
        if not value:
            return None
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return None

    def _loads_dict(self, value: str | None) -> dict[str, Any]:
        loaded = self._loads(value)
        return loaded if isinstance(loaded, dict) else {}

    def _loads_list(self, value: str | None) -> list[Any]:
        loaded = self._loads(value)
        return loaded if isinstance(loaded, list) else []
