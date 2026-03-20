from __future__ import annotations

from datetime import UTC, datetime, timedelta
from statistics import fmean

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.enums import (
    DecisionType,
    SignalDirection,
    SimulationMode,
    SimulationRunStatus,
    SimulationTradeStatus,
)
from app.models.market import MarketOutcome
from app.models.simulation import SignalDecision, SimulatedTrade, SimulationRun
from app.models.trade_signal import TradeSignal
from app.models.trader import Trader, TraderTrade
from app.schemas.simulation import (
    SimulatedTradeResponse,
    SimulationRunRequest,
    SimulationRunResponse,
    TraderSimulationSummary,
)


class SimulationService:
    """Deterministic Phase 1.5 simulation engine for copy-trade evaluation."""

    def __init__(self, db: Session):
        self.db = db

    def run_batch(self, payload: SimulationRunRequest) -> tuple[SimulationRun, list[SimulatedTrade]]:
        run = SimulationRun(
            name=payload.name,
            description=payload.description,
            mode=payload.mode,
            fixed_latency_ms=payload.fixed_latency_ms,
            default_slippage_bps=payload.default_slippage_bps,
            enabled=True,
            config_json=(
                f'{{"signal_ids": {payload.signal_ids or []}, "trader_id": {payload.trader_id}, '
                f'"market_id": {payload.market_id}}}'
            ),
            started_at=datetime.now(UTC),
            status=SimulationRunStatus.RUNNING,
        )
        self.db.add(run)
        self.db.flush()

        signals = self._select_signals(payload)
        simulated = [
            self.simulate_signal(
                signal=signal,
                simulation_run=run,
                mode=payload.mode,
                fixed_latency_ms=payload.fixed_latency_ms,
                default_slippage_bps=payload.default_slippage_bps,
            )
            for signal in signals
        ]

        run.status = SimulationRunStatus.COMPLETED
        run.finished_at = datetime.now(UTC)
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)
        return run, simulated

    def simulate_signal(
        self,
        signal: TradeSignal,
        simulation_run: SimulationRun | None,
        mode: str,
        fixed_latency_ms: int,
        default_slippage_bps: int,
    ) -> SimulatedTrade:
        """Simulate entry and mark-to-market exit using available outcome pricing.

        TODO: Replace this approximation with historical depth replay when orderbook history exists.
        """

        signal_generated_time = signal.signal_generated_time or signal.generated_at
        source_trade = signal.source_trade
        if source_trade is None:
            simulated = self._invalid_trade(
                signal,
                simulation_run,
                mode,
                "Missing source trade reference for signal simulation.",
            )
            self._store_default_decision(signal)
            return simulated

        outcome = self._find_outcome_for_trade(source_trade)
        if outcome is None or outcome.price is None:
            simulated = self._invalid_trade(
                signal,
                simulation_run,
                mode,
                "Missing outcome pricing required for slippage and PnL estimation.",
            )
            self._store_default_decision(signal)
            return simulated

        source_price = source_trade.price or outcome.price
        source_trade_time = signal.source_trade_time or source_trade.executed_at
        latency_ms = fixed_latency_ms if mode == SimulationMode.FIXED_LATENCY else (signal.delay_ms or fixed_latency_ms)
        signal.delay_ms = latency_ms
        signal.source_trade_time = source_trade_time
        signal.signal_generated_time = signal_generated_time

        entry_time = signal_generated_time + timedelta(milliseconds=latency_ms)
        estimated_slippage_pct = self.estimate_slippage_pct(
            source_trade=source_trade,
            outcome=outcome,
            default_slippage_bps=default_slippage_bps,
        )
        entry_price = self.estimate_effective_entry_price(
            source_price=source_price,
            current_price=outcome.price,
            side=source_trade.side,
            latency_ms=latency_ms,
            slippage_pct=estimated_slippage_pct,
        )
        exit_price = outcome.price
        pnl, pnl_pct = self.calculate_pnl(
            side=source_trade.side,
            quantity=source_trade.quantity,
            entry_price=entry_price,
            exit_price=exit_price,
        )

        status = SimulationTradeStatus.EXITED
        note = "Deterministic mark-to-market simulation using current outcome price as exit."
        if signal.direction == SignalDirection.IGNORE:
            status = SimulationTradeStatus.EXPIRED
            note = "Signal direction marked as ignore; simulation recorded as expired."

        simulated = SimulatedTrade(
            simulation_run_id=simulation_run.id if simulation_run else None,
            signal_id_ref=signal.id,
            trader_id_ref=signal.trader_id,
            market_id_ref=signal.market_id,
            outcome_id_ref=outcome.id,
            source_trade_id_ref=source_trade.id,
            source_trade_time=source_trade_time,
            signal_generated_time=signal_generated_time,
            simulated_entry_time=entry_time,
            latency_ms=latency_ms,
            entry_price=entry_price,
            source_price=source_price,
            estimated_slippage_pct=estimated_slippage_pct,
            quantity=source_trade.quantity,
            side=source_trade.side,
            exit_price=exit_price,
            pnl=pnl,
            pnl_pct=pnl_pct,
            status=status,
            simulation_mode=mode,
            notes=note,
        )
        self.db.add(signal)
        self.db.add(simulated)
        self._store_default_decision(signal)
        self.db.flush()
        return simulated

    def estimate_slippage_pct(
        self,
        source_trade: TraderTrade,
        outcome: MarketOutcome,
        default_slippage_bps: int,
    ) -> float:
        reference_price = outcome.price or source_trade.price or 0.5
        quantity_component = min((source_trade.quantity or 0.0) / 10000.0, 0.015)
        price_gap_component = abs((reference_price or 0.0) - (source_trade.price or reference_price)) * 0.15
        slippage = (default_slippage_bps / 10000.0) + quantity_component + price_gap_component
        return round(min(max(slippage, 0.0), 0.25), 6)

    def estimate_effective_entry_price(
        self,
        source_price: float,
        current_price: float,
        side: str,
        latency_ms: int,
        slippage_pct: float,
    ) -> float:
        latency_progress = min(max(latency_ms / 5000.0, 0.0), 1.0)
        drifted_price = source_price + ((current_price - source_price) * latency_progress)
        slippage_multiplier = 1 + slippage_pct if side.lower() == "buy" else 1 - slippage_pct
        effective_price = drifted_price * slippage_multiplier
        return round(min(max(effective_price, 0.001), 0.999), 6)

    def calculate_pnl(self, side: str, quantity: float, entry_price: float, exit_price: float) -> tuple[float, float]:
        direction = 1 if side.lower() == "buy" else -1
        pnl = (exit_price - entry_price) * quantity * direction
        cost_basis = max(entry_price * quantity, 0.0001)
        pnl_pct = pnl / cost_basis
        return round(pnl, 6), round(pnl_pct, 6)

    def list_results(
        self,
        trader_id: int | None = None,
        market_id: int | None = None,
        status: str | None = None,
        simulation_run_id: int | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
    ) -> list[SimulatedTradeResponse]:
        stmt: Select[tuple[SimulatedTrade]] = (
            select(SimulatedTrade)
            .options(joinedload(SimulatedTrade.signal))
            .order_by(SimulatedTrade.created_at.desc())
        )
        if trader_id is not None:
            stmt = stmt.where(SimulatedTrade.trader_id_ref == trader_id)
        if market_id is not None:
            stmt = stmt.where(SimulatedTrade.market_id_ref == market_id)
        if status is not None:
            stmt = stmt.where(SimulatedTrade.status == status)
        if simulation_run_id is not None:
            stmt = stmt.where(SimulatedTrade.simulation_run_id == simulation_run_id)
        if started_from is not None:
            stmt = stmt.where(SimulatedTrade.created_at >= started_from)
        if started_to is not None:
            stmt = stmt.where(SimulatedTrade.created_at <= started_to)
        results = self.db.scalars(stmt).all()
        return [SimulatedTradeResponse.model_validate(item) for item in results]

    def get_result(self, result_id: int) -> SimulatedTradeResponse | None:
        result = self.db.get(SimulatedTrade, result_id)
        if result is None:
            return None
        return SimulatedTradeResponse.model_validate(result)

    def get_trader_summary(self, trader_id: int) -> TraderSimulationSummary | None:
        trader = self.db.get(Trader, trader_id)
        if trader is None:
            return None

        simulations = list(
            self.db.scalars(
                select(SimulatedTrade)
                .where(SimulatedTrade.trader_id_ref == trader_id)
                .order_by(SimulatedTrade.created_at.desc())
            ).all()
        )
        exited = [item for item in simulations if item.status == SimulationTradeStatus.EXITED]
        invalid = [item for item in simulations if item.status == SimulationTradeStatus.INVALID]
        wins = [item for item in exited if (item.pnl or 0.0) > 0]
        pnl_values = [item.pnl or 0.0 for item in exited]
        pnl_pct_values = [item.pnl_pct or 0.0 for item in exited]
        return TraderSimulationSummary(
            trader_id=trader.id,
            trader_name=trader.display_name,
            total_simulated_trades=len(simulations),
            exited_trades=len(exited),
            invalid_trades=len(invalid),
            total_pnl=round(sum(pnl_values), 6),
            average_pnl_pct=round(fmean(pnl_pct_values), 6) if pnl_pct_values else 0.0,
            win_rate=round((len(wins) / len(exited)), 6) if exited else 0.0,
            last_simulated_at=simulations[0].created_at if simulations else None,
        )

    def _select_signals(self, payload: SimulationRunRequest) -> list[TradeSignal]:
        stmt = select(TradeSignal).options(
            joinedload(TradeSignal.source_trade),
            joinedload(TradeSignal.simulations),
        )
        if payload.signal_ids:
            stmt = stmt.where(TradeSignal.id.in_(payload.signal_ids))
        if payload.trader_id is not None:
            stmt = stmt.where(TradeSignal.trader_id == payload.trader_id)
        if payload.market_id is not None:
            stmt = stmt.where(TradeSignal.market_id == payload.market_id)
        return list(self.db.scalars(stmt.order_by(TradeSignal.generated_at.desc())).unique().all())

    def _find_outcome_for_trade(self, source_trade: TraderTrade) -> MarketOutcome | None:
        return self.db.scalar(
            select(MarketOutcome).where(
                MarketOutcome.market_id == source_trade.market_id,
                MarketOutcome.outcome_name == source_trade.outcome_name,
            )
        )

    def _invalid_trade(
        self,
        signal: TradeSignal,
        simulation_run: SimulationRun | None,
        mode: str,
        reason: str,
    ) -> SimulatedTrade:
        simulated = SimulatedTrade(
            simulation_run_id=simulation_run.id if simulation_run else None,
            signal_id_ref=signal.id,
            trader_id_ref=signal.trader_id,
            market_id_ref=signal.market_id,
            source_trade_id_ref=signal.source_trade_id,
            source_trade_time=signal.source_trade_time,
            signal_generated_time=signal.signal_generated_time or signal.generated_at,
            simulated_entry_time=None,
            latency_ms=signal.delay_ms,
            entry_price=None,
            source_price=None,
            estimated_slippage_pct=None,
            quantity=None,
            side=None,
            exit_price=None,
            pnl=None,
            pnl_pct=None,
            status=SimulationTradeStatus.INVALID,
            simulation_mode=mode,
            notes=reason,
        )
        self.db.add(simulated)
        self.db.flush()
        return simulated

    def _store_default_decision(self, signal: TradeSignal) -> None:
        existing = self.db.scalar(
            select(SignalDecision).where(
                SignalDecision.signal_id_ref == signal.id,
                SignalDecision.decision_type == DecisionType.AUTO,
            )
        )
        if existing is not None:
            return
        self.db.add(
            SignalDecision(
                signal_id_ref=signal.id,
                decision_type=DecisionType.AUTO,
                decided_by="simulation_service",
                reason="Automatic Phase 1.5 simulation evaluation.",
                metadata_json='{"execution":"disabled","phase":"1.5"}',
                decided_at=datetime.now(UTC),
            )
        )

    def list_run_responses(self) -> list[SimulationRunResponse]:
        runs = list(self.db.scalars(select(SimulationRun).order_by(SimulationRun.created_at.desc())).all())
        return [SimulationRunResponse.model_validate(item) for item in runs]
