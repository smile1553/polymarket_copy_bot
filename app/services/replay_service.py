from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.enums import ReplayRunStatus
from app.models.paper import PaperFill, PaperOrder, PaperPosition
from app.models.position_lifecycle import PositionExitEvent, PositionLifecycleState
from app.models.replay import ReplayEvent, ReplayResult, ReplayRun
from app.models.shadow import ExternalSyncState, VirtualAccount, VirtualAccountSnapshot, VirtualLedgerEntry
from app.models.trader import Trader, TraderTrade
from app.models.trader_selection import TraderRotationEvent
from app.schemas.shadow import (
    ReplayEventResponse,
    ReplayResultResponse,
    ReplayRunCreateRequest,
    ReplayRunDetailResponse,
    ReplayRunResponse,
)
from app.services.exit_policy_service import ExitPolicyService
from app.services.position_lifecycle_service import PositionLifecycleService
from app.services.shadow_trading_service import ShadowTradingService
from app.services.trader_selection_service import TraderSelectionService


@dataclass(slots=True)
class ReplayCounters:
    followed_trades: int = 0
    skipped_trades: int = 0
    rejected_by_risk: int = 0


class ReplayService:
    """Historical replay runner over tracked trades using existing shadow-mode logic."""

    def __init__(self, db: Session):
        self.db = db
        self.shadow = ShadowTradingService(db)
        self.selection = TraderSelectionService(db)
        self.lifecycle = PositionLifecycleService(db)
        self.exit_policy = ExitPolicyService(db)

    def create_and_run(self, payload: ReplayRunCreateRequest) -> ReplayRunDetailResponse:
        run = ReplayRun(
            name=payload.run_name or f"replay-{payload.from_time.date()}-{payload.to_time.date()}",
            status=ReplayRunStatus.PENDING,
            from_time=payload.from_time,
            to_time=payload.to_time,
            tracked_wallets_json=json.dumps(payload.tracked_wallets or []),
            profile_config_json=json.dumps(
                {
                    "selection_profile_id": payload.selection_profile_id,
                    "portfolio_config_id": payload.portfolio_config_id,
                    "risk_config_id": payload.risk_config_id,
                    "copytrade_config_id": payload.copytrade_config_id,
                    "starting_capital_override": payload.starting_capital_override,
                    "reset_virtual_account_before_run": payload.reset_virtual_account_before_run,
                    "trader_ids": payload.trader_ids or [],
                }
            ),
            notes=payload.notes,
        )
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)
        self._run_replay(run, payload)
        return self.get_run(run.id)  # type: ignore[return-value]

    def list_runs(self) -> list[ReplayRunResponse]:
        rows = list(self.db.scalars(select(ReplayRun).order_by(ReplayRun.created_at.desc())).all())
        return [ReplayRunResponse.model_validate(item) for item in rows]

    def get_run(self, run_id: int) -> ReplayRunDetailResponse | None:
        run = self.db.get(ReplayRun, run_id)
        if run is None:
            return None
        latest_result = None
        if run.results:
            latest_result = ReplayResultResponse.model_validate(sorted(run.results, key=lambda item: item.created_at)[-1])
        return ReplayRunDetailResponse(**ReplayRunResponse.model_validate(run).model_dump(), latest_result=latest_result)

    def list_events(self, run_id: int) -> list[ReplayEventResponse]:
        rows = list(
            self.db.scalars(
                select(ReplayEvent).where(ReplayEvent.replay_run_id_ref == run_id).order_by(ReplayEvent.event_time.asc(), ReplayEvent.id.asc())
            ).all()
        )
        return [ReplayEventResponse.model_validate(item) for item in rows]

    def get_result(self, run_id: int) -> ReplayResultResponse | None:
        result = self.db.scalar(
            select(ReplayResult).where(ReplayResult.replay_run_id_ref == run_id).order_by(ReplayResult.created_at.desc())
        )
        if result is None:
            return None
        return ReplayResultResponse.model_validate(result)

    def _run_replay(self, run: ReplayRun, payload: ReplayRunCreateRequest) -> None:
        now = datetime.now(UTC)
        run.status = ReplayRunStatus.RUNNING
        run.started_at = now
        self.db.add(run)
        self.db.commit()

        try:
            if payload.reset_virtual_account_before_run:
                self._reset_runtime_state(payload.starting_capital_override)
                self._record_event(run, payload.from_time, "runtime_reset", "system", None, {"starting_capital_override": payload.starting_capital_override})

            trades = self._load_trades(payload)
            counters = ReplayCounters()
            rotation_baseline = self._rotation_event_count()
            for trade in trades:
                selection_result = self.selection.evaluate_all()
                self._record_event(
                    run,
                    trade.executed_at,
                    "selection_evaluated",
                    "selection",
                    trade.trader_id,
                    {
                        "active_count": selection_result.active_count,
                        "watchlist_count": selection_result.watchlist_count,
                        "changed_count": selection_result.changed_count,
                    },
                )
                decision = self.shadow.evaluate_trade(trade)
                if decision.eligible:
                    processed = self.shadow.process_trade(trade)
                    if processed:
                        counters.followed_trades += 1
                        self._record_event(
                            run,
                            trade.executed_at,
                            "trade_followed",
                            "trader_trade",
                            trade.id,
                            {
                                "trader_id": trade.trader_id,
                                "market_id": trade.market_id,
                                "order_amount": decision.order_amount,
                                "quantity": decision.quantity,
                            },
                        )
                    else:
                        counters.skipped_trades += 1
                        self._record_event(run, trade.executed_at, "trade_skipped", "trader_trade", trade.id, {"reason": "already_processed"})
                else:
                    counters.skipped_trades += 1
                    if "risk" in decision.reason.lower() or "limit" in decision.reason.lower() or "halt" in decision.reason.lower():
                        counters.rejected_by_risk += 1
                    self._record_event(
                        run,
                        trade.executed_at,
                        "trade_skipped",
                        "trader_trade",
                        trade.id,
                        {"reason": decision.reason, "eligible": False},
                    )
                    account = self.db.scalar(select(VirtualAccount).order_by(VirtualAccount.created_at.asc()))
                    if account is not None and account.is_halted:
                        run.status = ReplayRunStatus.HALTED
                        run.finished_at = datetime.now(UTC)
                        self._finalize_result(run, counters, rotation_baseline)
                        self.db.commit()
                        return
                exit_summary = self.exit_policy.evaluate(trade.executed_at)
                self._record_event(
                    run,
                    trade.executed_at,
                    "exit_policy_evaluated",
                    "position_lifecycle",
                    None,
                    {
                        "legacy_count": exit_summary.legacy_count,
                        "closed_count": exit_summary.closed_count,
                        "forced_close_count": exit_summary.forced_close_count,
                    },
                )

            run.status = ReplayRunStatus.COMPLETED
            run.finished_at = datetime.now(UTC)
            self._finalize_result(run, counters, rotation_baseline)
            self.db.commit()
        except Exception as exc:
            run.status = ReplayRunStatus.FAILED
            run.finished_at = datetime.now(UTC)
            run.result_summary_json = json.dumps({"error": str(exc)})
            self.db.add(run)
            self.db.commit()
            raise

    def _finalize_result(self, run: ReplayRun, counters: ReplayCounters, rotation_baseline: int) -> None:
        account = self.db.scalar(select(VirtualAccount).order_by(VirtualAccount.created_at.asc()))
        if account is None:
            account = self.shadow._default_account()
        total_rotation_events = max(self._rotation_event_count() - rotation_baseline, 0)
        lifecycle_metrics = self.lifecycle.metrics_snapshot()
        result_payload = {
            "final_equity": account.equity,
            "realized_pnl": account.realized_pnl,
            "unrealized_pnl": account.unrealized_pnl,
            "max_drawdown_pct": account.max_drawdown_pct,
            "followed_trades": counters.followed_trades,
            "skipped_trades": counters.skipped_trades,
            "rejected_by_risk": counters.rejected_by_risk,
            "rotation_events": total_rotation_events,
            "halted": account.is_halted,
            "halt_reason": account.halt_reason,
            **lifecycle_metrics,
        }
        run.result_summary_json = json.dumps(result_payload)
        self.db.add(
            ReplayResult(
                replay_run_id_ref=run.id,
                final_equity=account.equity,
                realized_pnl=account.realized_pnl,
                unrealized_pnl=account.unrealized_pnl,
                max_drawdown_pct=account.max_drawdown_pct,
                total_followed_trades=counters.followed_trades,
                total_skipped_trades=counters.skipped_trades,
                total_rejected_by_risk=counters.rejected_by_risk,
                total_rotation_events=total_rotation_events,
                halt_triggered=account.is_halted,
                halt_reason=account.halt_reason,
                result_json=json.dumps(result_payload),
            )
        )
        self.db.add(run)

    def _load_trades(self, payload: ReplayRunCreateRequest) -> list[TraderTrade]:
        stmt = select(TraderTrade).where(
            TraderTrade.executed_at >= payload.from_time,
            TraderTrade.executed_at <= payload.to_time,
        ).order_by(TraderTrade.executed_at.asc(), TraderTrade.id.asc())
        if payload.trader_ids:
            stmt = stmt.where(TraderTrade.trader_id.in_(payload.trader_ids))
        elif payload.tracked_wallets:
            trader_ids = list(
                self.db.scalars(select(Trader.id).where(Trader.wallet_address.in_(payload.tracked_wallets))).all()
            )
            if trader_ids:
                stmt = stmt.where(TraderTrade.trader_id.in_(trader_ids))
        return list(self.db.scalars(stmt).all())

    def _record_event(self, run: ReplayRun, event_time: datetime, event_type: str, source_type: str, source_id: int | None, payload: dict[str, object]) -> None:
        self.db.add(
            ReplayEvent(
                replay_run_id_ref=run.id,
                event_time=self._normalize_dt(event_time),
                event_type=event_type,
                source_type=source_type,
                source_id=source_id,
                payload_json=json.dumps(payload),
            )
        )
        self.db.flush()

    def _reset_runtime_state(self, starting_capital_override: float | None) -> None:
        self.db.execute(delete(PaperFill))
        self.db.execute(delete(PaperOrder))
        self.db.execute(delete(PaperPosition))
        self.db.execute(delete(PositionExitEvent))
        self.db.execute(delete(PositionLifecycleState))
        self.db.execute(delete(VirtualAccountSnapshot))
        self.db.execute(delete(VirtualLedgerEntry))
        self.db.execute(
            delete(ExternalSyncState).where(
                ExternalSyncState.source_name == "shadow",
                ExternalSyncState.entity_type == "trade_process",
            )
        )
        account = self.db.scalar(select(VirtualAccount).order_by(VirtualAccount.created_at.asc()))
        if account is None:
            account = self.shadow._default_account()
        new_starting_capital = starting_capital_override if starting_capital_override is not None else account.starting_capital
        account.starting_capital = new_starting_capital
        account.cash_balance = new_starting_capital
        account.reserved_balance = 0.0
        account.equity = new_starting_capital
        account.realized_pnl = 0.0
        account.unrealized_pnl = 0.0
        account.max_drawdown_pct = 0.0
        account.daily_pnl = 0.0
        account.is_halted = False
        account.halt_reason = None
        self.db.add(account)
        self.shadow._record_ledger(account, "deposit", "replay_reset", account.id, new_starting_capital, {"replay_reset": True})
        self.shadow._create_snapshot(account)
        self.db.commit()

    def _rotation_event_count(self) -> int:
        return self.db.query(TraderRotationEvent).count()

    def _normalize_dt(self, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value
