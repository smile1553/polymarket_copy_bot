from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from statistics import fmean, pstdev

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.enums import AttributionType, PaperOrderStatus, PaperPositionStatus
from app.models.analytics import PerformanceAttribution, PortfolioSnapshot, StrategyDiagnostic
from app.models.market import Market
from app.models.paper import PaperFill, PaperOrder, PaperPosition
from app.models.trade_signal import TradeSignal
from app.models.trader import Trader
from app.schemas.analytics import (
    DrawdownResponse,
    PaperPerformanceSummary,
    PerformanceAttributionResponse,
    PortfolioSnapshotResponse,
    PortfolioSummaryResponse,
    StrategyDiagnosticResponse,
)


@dataclass
class _ComputedPortfolioMetrics:
    total_realized_pnl: float
    total_unrealized_pnl: float
    total_exposure: float
    open_position_count: int
    closed_position_count: int
    win_rate: float
    avg_return_pct: float
    max_drawdown: float
    sharpe_like_ratio: float


class PortfolioAnalyticsService:
    """Computes portfolio and diagnostic analytics from paper trading artifacts.

    TODO: Replace simplified return-series approximations with true equity/NAV history when available.
    """

    def __init__(self, db: Session):
        self.db = db

    def compute_portfolio_summary(self) -> PortfolioSummaryResponse:
        metrics = self._compute_metrics()
        last_snapshot = self.db.scalar(select(PortfolioSnapshot).order_by(PortfolioSnapshot.snapshot_time.desc()).limit(1))
        return PortfolioSummaryResponse(
            total_realized_pnl=metrics.total_realized_pnl,
            total_unrealized_pnl=metrics.total_unrealized_pnl,
            total_exposure=metrics.total_exposure,
            open_position_count=metrics.open_position_count,
            closed_position_count=metrics.closed_position_count,
            win_rate=metrics.win_rate,
            avg_return_pct=metrics.avg_return_pct,
            max_drawdown=metrics.max_drawdown,
            sharpe_like_ratio=metrics.sharpe_like_ratio,
            last_snapshot_time=last_snapshot.snapshot_time if last_snapshot else None,
        )

    def create_snapshot(self, snapshot_time: datetime | None = None) -> PortfolioSnapshot:
        metrics = self._compute_metrics()
        snapshot = PortfolioSnapshot(
            snapshot_time=snapshot_time or datetime.now(UTC),
            total_realized_pnl=metrics.total_realized_pnl,
            total_unrealized_pnl=metrics.total_unrealized_pnl,
            total_exposure=metrics.total_exposure,
            open_position_count=metrics.open_position_count,
            closed_position_count=metrics.closed_position_count,
            win_rate=metrics.win_rate,
            avg_return_pct=metrics.avg_return_pct,
            max_drawdown=metrics.max_drawdown,
            sharpe_like_ratio=metrics.sharpe_like_ratio,
        )
        self.db.add(snapshot)
        self.db.commit()
        self.db.refresh(snapshot)
        return snapshot

    def list_snapshots(
        self,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
    ) -> list[PortfolioSnapshotResponse]:
        stmt: Select[tuple[PortfolioSnapshot]] = select(PortfolioSnapshot).order_by(PortfolioSnapshot.snapshot_time.desc())
        if started_from is not None:
            stmt = stmt.where(PortfolioSnapshot.snapshot_time >= started_from)
        if started_to is not None:
            stmt = stmt.where(PortfolioSnapshot.snapshot_time <= started_to)
        snapshots = self.db.scalars(stmt).all()
        return [PortfolioSnapshotResponse.model_validate(item) for item in snapshots]

    def get_drawdown_summary(self) -> DrawdownResponse:
        series = self._portfolio_equity_series()
        if not series:
            return DrawdownResponse(max_drawdown=0.0, latest_equity=0.0, peak_equity=0.0, trough_equity=0.0)

        running_peak = series[0]
        trough = series[0]
        max_drawdown = 0.0
        for value in series:
            running_peak = max(running_peak, value)
            trough = min(trough, value)
            if running_peak > 0:
                max_drawdown = max(max_drawdown, (running_peak - value) / running_peak)
        return DrawdownResponse(
            max_drawdown=round(max_drawdown, 6),
            latest_equity=round(series[-1], 6),
            peak_equity=round(max(series), 6),
            trough_equity=round(min(series), 6),
        )

    def compute_and_store_attributions(self, attribution_time: datetime | None = None) -> list[PerformanceAttribution]:
        now = attribution_time or datetime.now(UTC)
        attributions = [
            *self._build_trader_attributions(now),
            *self._build_market_attributions(now),
            *self._build_category_attributions(now),
            *self._build_signal_rule_attributions(now),
        ]
        self.db.add_all(attributions)
        self.db.commit()
        return attributions

    def list_attributions(
        self,
        attribution_type: str | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
    ) -> list[PerformanceAttributionResponse]:
        stmt: Select[tuple[PerformanceAttribution]] = select(PerformanceAttribution).order_by(
            PerformanceAttribution.attribution_time.desc()
        )
        if attribution_type is not None:
            stmt = stmt.where(PerformanceAttribution.attribution_type == attribution_type)
        if started_from is not None:
            stmt = stmt.where(PerformanceAttribution.attribution_time >= started_from)
        if started_to is not None:
            stmt = stmt.where(PerformanceAttribution.attribution_time <= started_to)
        rows = self.db.scalars(stmt).all()
        return [PerformanceAttributionResponse.model_validate(item) for item in rows]

    def compute_and_store_diagnostics(self, diagnostic_time: datetime | None = None) -> list[StrategyDiagnostic]:
        now = diagnostic_time or datetime.now(UTC)
        diagnostics = [
            *self._build_trader_diagnostics(now),
            *self._build_market_diagnostics(now),
            *self._build_category_diagnostics(now),
            *self._build_signal_diagnostics(now),
        ]
        self.db.add_all(diagnostics)
        self.db.commit()
        return diagnostics

    def list_diagnostics(
        self,
        category: str | None = None,
        trader_id: int | None = None,
        market_id: int | None = None,
        category_filter: str | None = None,
        metric_name_prefix: str | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
    ) -> list[StrategyDiagnosticResponse]:
        stmt: Select[tuple[StrategyDiagnostic]] = select(StrategyDiagnostic).order_by(
            StrategyDiagnostic.diagnostic_time.desc(),
            StrategyDiagnostic.metric_value.desc(),
        )
        if category is not None:
            stmt = stmt.where(StrategyDiagnostic.category == category)
        if trader_id is not None:
            stmt = stmt.where(StrategyDiagnostic.trader_id_ref == trader_id)
        if market_id is not None:
            stmt = stmt.where(StrategyDiagnostic.market_id_ref == market_id)
        if category_filter is not None:
            stmt = stmt.where(StrategyDiagnostic.category == category_filter)
        if metric_name_prefix is not None:
            stmt = stmt.where(StrategyDiagnostic.metric_name.like(f"{metric_name_prefix}%"))
        if started_from is not None:
            stmt = stmt.where(StrategyDiagnostic.diagnostic_time >= started_from)
        if started_to is not None:
            stmt = stmt.where(StrategyDiagnostic.diagnostic_time <= started_to)
        rows = self.db.scalars(stmt).all()
        return [StrategyDiagnosticResponse.model_validate(item) for item in rows]

    def get_trader_performance_summary(self, trader_id: int) -> PaperPerformanceSummary:
        orders = list(
            self.db.scalars(
                select(PaperOrder).where(PaperOrder.trader_id_ref == trader_id).order_by(PaperOrder.created_at.desc())
            ).all()
        )
        return self._performance_summary_from_orders(orders)

    def get_signal_performance_summary(self, signal_id: int) -> PaperPerformanceSummary:
        orders = list(
            self.db.scalars(
                select(PaperOrder).where(PaperOrder.signal_id_ref == signal_id).order_by(PaperOrder.created_at.desc())
            ).all()
        )
        return self._performance_summary_from_orders(orders)

    def recent_trader_diagnostics(self, trader_id: int, limit: int = 5) -> list[StrategyDiagnosticResponse]:
        rows = self.db.scalars(
            select(StrategyDiagnostic)
            .where(StrategyDiagnostic.trader_id_ref == trader_id)
            .order_by(StrategyDiagnostic.diagnostic_time.desc())
            .limit(limit)
        ).all()
        return [StrategyDiagnosticResponse.model_validate(item) for item in rows]

    def recent_signal_diagnostics(self, signal_id: int, limit: int = 5) -> list[StrategyDiagnosticResponse]:
        signal = self.db.get(TradeSignal, signal_id)
        if signal is None:
            return []
        rows = self.db.scalars(
            select(StrategyDiagnostic)
            .where(StrategyDiagnostic.market_id_ref == signal.market_id)
            .order_by(StrategyDiagnostic.diagnostic_time.desc())
            .limit(limit)
        ).all()
        return [StrategyDiagnosticResponse.model_validate(item) for item in rows]

    def _compute_metrics(self) -> _ComputedPortfolioMetrics:
        positions = list(self.db.scalars(select(PaperPosition)).all())
        orders = list(self.db.scalars(select(PaperOrder)).all())

        total_realized_pnl = round(sum(item.realized_pnl for item in positions), 6)
        total_unrealized_pnl = round(sum(item.unrealized_pnl for item in positions), 6)
        total_exposure = round(sum(item.quantity * item.avg_entry_price for item in positions if item.status == PaperPositionStatus.OPEN), 6)
        open_positions = [item for item in positions if item.status == PaperPositionStatus.OPEN]
        closed_positions = [item for item in positions if item.status == PaperPositionStatus.CLOSED]
        order_returns = self._order_return_series(orders)
        positive_returns = [item for item in order_returns if item > 0]
        win_rate = round((len(positive_returns) / len(order_returns)), 6) if order_returns else 0.0
        avg_return_pct = round(fmean(order_returns), 6) if order_returns else 0.0
        drawdown = self._drawdown_from_returns(order_returns)
        sharpe_like_ratio = self._sharpe_like_ratio(order_returns)
        return _ComputedPortfolioMetrics(
            total_realized_pnl=total_realized_pnl,
            total_unrealized_pnl=total_unrealized_pnl,
            total_exposure=total_exposure,
            open_position_count=len(open_positions),
            closed_position_count=len(closed_positions),
            win_rate=win_rate,
            avg_return_pct=avg_return_pct,
            max_drawdown=drawdown,
            sharpe_like_ratio=sharpe_like_ratio,
        )

    def _portfolio_equity_series(self) -> list[float]:
        fills = list(self.db.scalars(select(PaperFill).order_by(PaperFill.fill_time.asc())).all())
        positions = list(self.db.scalars(select(PaperPosition)).all())
        if not fills and not positions:
            return []

        equity = 0.0
        series: list[float] = []
        for fill in fills:
            order = fill.paper_order
            if order is None:
                continue
            exposure = fill.fill_price * fill.fill_quantity
            sign = 1 if order.side.lower() == "buy" else -1
            equity += (sign * exposure * 0.01) - fill.fee
            series.append(round(equity, 6))

        series.append(round(equity + sum(item.realized_pnl + item.unrealized_pnl for item in positions), 6))
        return series

    def _drawdown_from_returns(self, returns: list[float]) -> float:
        if not returns:
            return 0.0
        equity = 1.0
        peak = 1.0
        max_drawdown = 0.0
        for ret in returns:
            equity *= 1.0 + ret
            peak = max(peak, equity)
            if peak > 0:
                max_drawdown = max(max_drawdown, (peak - equity) / peak)
        return round(max_drawdown, 6)

    def _sharpe_like_ratio(self, returns: list[float]) -> float:
        if len(returns) < 2:
            return 0.0
        volatility = pstdev(returns)
        if volatility == 0:
            return 0.0
        return round(fmean(returns) / volatility, 6)

    def _order_return_series(self, orders: list[PaperOrder]) -> list[float]:
        series: list[float] = []
        for order in orders:
            if order.status != PaperOrderStatus.FILLED or not order.fills:
                continue
            current_price = order.outcome.price if order.outcome and order.outcome.price is not None else order.effective_price
            if current_price in {None, 0.0} or not order.effective_price:
                continue
            direction = 1 if order.side.lower() == "buy" else -1
            ret = ((current_price - order.effective_price) / order.effective_price) * direction
            series.append(round(ret, 6))
        return series

    def _performance_summary_from_orders(self, orders: list[PaperOrder]) -> PaperPerformanceSummary:
        filled_orders = [item for item in orders if item.status == PaperOrderStatus.FILLED]
        returns = self._order_return_series(orders)
        pnl_values: list[float] = []
        last_fill_time = None
        for order in filled_orders:
            if not order.fills or not order.effective_price:
                continue
            fill = order.fills[-1]
            current_price = order.outcome.price if order.outcome and order.outcome.price is not None else order.effective_price
            direction = 1 if order.side.lower() == "buy" else -1
            pnl_values.append((current_price - order.effective_price) * (order.requested_quantity or 0.0) * direction)
            if last_fill_time is None or fill.fill_time > last_fill_time:
                last_fill_time = fill.fill_time
        wins = [item for item in returns if item > 0]
        return PaperPerformanceSummary(
            total_orders=len(orders),
            filled_orders=len(filled_orders),
            total_pnl=round(sum(pnl_values), 6),
            avg_return_pct=round(fmean(returns), 6) if returns else 0.0,
            win_rate=round((len(wins) / len(returns)), 6) if returns else 0.0,
            last_fill_time=last_fill_time,
        )

    def _build_trader_attributions(self, now: datetime) -> list[PerformanceAttribution]:
        rows = self.db.execute(
            select(
                PaperOrder.trader_id_ref,
                func.count(PaperOrder.id),
            )
            .where(PaperOrder.status == PaperOrderStatus.FILLED)
            .group_by(PaperOrder.trader_id_ref)
        ).all()
        attributions: list[PerformanceAttribution] = []
        for trader_id, trade_count in rows:
            orders = list(self.db.scalars(select(PaperOrder).where(PaperOrder.trader_id_ref == trader_id)).all())
            perf = self._performance_summary_from_orders(orders)
            attributions.append(
                PerformanceAttribution(
                    attribution_time=now,
                    attribution_type=AttributionType.TRADER,
                    reference_id=str(trader_id),
                    pnl_contribution=perf.total_pnl,
                    trade_count=trade_count,
                    win_rate=perf.win_rate,
                    avg_return_pct=perf.avg_return_pct,
                    metric_json=f'{{"filled_orders": {perf.filled_orders}}}',
                )
            )
        return attributions

    def _build_market_attributions(self, now: datetime) -> list[PerformanceAttribution]:
        rows = self.db.execute(
            select(PaperOrder.market_id_ref, func.count(PaperOrder.id))
            .where(PaperOrder.status == PaperOrderStatus.FILLED)
            .group_by(PaperOrder.market_id_ref)
        ).all()
        result: list[PerformanceAttribution] = []
        for market_id, trade_count in rows:
            orders = list(self.db.scalars(select(PaperOrder).where(PaperOrder.market_id_ref == market_id)).all())
            perf = self._performance_summary_from_orders(orders)
            result.append(
                PerformanceAttribution(
                    attribution_time=now,
                    attribution_type=AttributionType.MARKET,
                    reference_id=str(market_id),
                    pnl_contribution=perf.total_pnl,
                    trade_count=trade_count,
                    win_rate=perf.win_rate,
                    avg_return_pct=perf.avg_return_pct,
                    metric_json=f'{{"filled_orders": {perf.filled_orders}}}',
                )
            )
        return result

    def _build_category_attributions(self, now: datetime) -> list[PerformanceAttribution]:
        markets = {item.id: item for item in self.db.scalars(select(Market)).all()}
        buckets: dict[str, list[PaperOrder]] = {}
        for order in self.db.scalars(select(PaperOrder).where(PaperOrder.status == PaperOrderStatus.FILLED)).all():
            market = markets.get(order.market_id_ref)
            category = market.category if market and market.category else "unknown"
            buckets.setdefault(category, []).append(order)
        result: list[PerformanceAttribution] = []
        for category, orders in buckets.items():
            perf = self._performance_summary_from_orders(orders)
            result.append(
                PerformanceAttribution(
                    attribution_time=now,
                    attribution_type=AttributionType.CATEGORY,
                    reference_id=category,
                    pnl_contribution=perf.total_pnl,
                    trade_count=len(orders),
                    win_rate=perf.win_rate,
                    avg_return_pct=perf.avg_return_pct,
                    metric_json=f'{{"filled_orders": {perf.filled_orders}}}',
                )
            )
        return result

    def _build_signal_rule_attributions(self, now: datetime) -> list[PerformanceAttribution]:
        buckets: dict[str, list[PaperOrder]] = {}
        for order in self.db.scalars(select(PaperOrder).where(PaperOrder.status == PaperOrderStatus.FILLED)).all():
            signal = order.signal
            rule = signal.direction if signal else "unknown"
            buckets.setdefault(rule, []).append(order)
        result: list[PerformanceAttribution] = []
        for rule, orders in buckets.items():
            perf = self._performance_summary_from_orders(orders)
            result.append(
                PerformanceAttribution(
                    attribution_time=now,
                    attribution_type=AttributionType.SIGNAL_RULE,
                    reference_id=str(rule),
                    pnl_contribution=perf.total_pnl,
                    trade_count=len(orders),
                    win_rate=perf.win_rate,
                    avg_return_pct=perf.avg_return_pct,
                    metric_json=f'{{"filled_orders": {perf.filled_orders}}}',
                )
            )
        return result

    def _build_trader_diagnostics(self, now: datetime) -> list[StrategyDiagnostic]:
        traders = list(self.db.scalars(select(Trader)).all())
        diagnostics: list[StrategyDiagnostic] = []
        for trader in traders:
            perf = self.get_trader_performance_summary(trader.id)
            diagnostics.append(
                StrategyDiagnostic(
                    diagnostic_time=now,
                    trader_id_ref=trader.id,
                    market_id_ref=None,
                    category="traders",
                    metric_name="trader_contribution_rank",
                    metric_value=perf.total_pnl,
                    metric_json=f'{{"win_rate": {perf.win_rate}, "filled_orders": {perf.filled_orders}}}',
                    notes="Higher values indicate stronger paper PnL contribution.",
                )
            )
            last_trade_at = self._normalize_datetime(trader.last_trade_at)
            if last_trade_at is None or last_trade_at < now - timedelta(days=14):
                diagnostics.append(
                    StrategyDiagnostic(
                        diagnostic_time=now,
                        trader_id_ref=trader.id,
                        market_id_ref=None,
                        category="traders",
                        metric_name="stale_trader",
                        metric_value=trader.score,
                        metric_json=f'{{"score_decay_factor": {trader.score}, "last_trade_at": "{last_trade_at}"}}',
                        notes="Trader has stale recent activity or missing recent trades.",
                    )
                )
            if perf.avg_return_pct < 0:
                diagnostics.append(
                    StrategyDiagnostic(
                        diagnostic_time=now,
                        trader_id_ref=trader.id,
                        market_id_ref=None,
                        category="traders",
                        metric_name="underperforming_trader",
                        metric_value=perf.avg_return_pct,
                        metric_json=f'{{"total_pnl": {perf.total_pnl}}}',
                        notes="Paper returns are negative on recent filled orders.",
                    )
                )
        return diagnostics

    def _build_market_diagnostics(self, now: datetime) -> list[StrategyDiagnostic]:
        markets = list(self.db.scalars(select(Market)).all())
        diagnostics: list[StrategyDiagnostic] = []
        for market in markets:
            orders = list(self.db.scalars(select(PaperOrder).where(PaperOrder.market_id_ref == market.id)).all())
            perf = self._performance_summary_from_orders(orders)
            diagnostics.append(
                StrategyDiagnostic(
                    diagnostic_time=now,
                    trader_id_ref=None,
                    market_id_ref=market.id,
                    category="markets",
                    metric_name="market_profitability_rank",
                    metric_value=perf.total_pnl,
                    metric_json=f'{{"avg_return_pct": {perf.avg_return_pct}}}',
                    notes="Market-level contribution based on paper execution results.",
                )
            )
        return diagnostics

    def _build_category_diagnostics(self, now: datetime) -> list[StrategyDiagnostic]:
        markets = {item.id: item for item in self.db.scalars(select(Market)).all()}
        buckets: dict[str, list[PaperOrder]] = {}
        for order in self.db.scalars(select(PaperOrder)).all():
            market = markets.get(order.market_id_ref)
            category = market.category if market and market.category else "unknown"
            buckets.setdefault(category, []).append(order)
        diagnostics: list[StrategyDiagnostic] = []
        for category, orders in buckets.items():
            perf = self._performance_summary_from_orders(orders)
            avg_slippage = fmean(
                [
                    abs((order.effective_price or 0.0) - (order.requested_price or 0.0))
                    for order in orders
                    if order.effective_price is not None and order.requested_price is not None
                ]
            ) if orders else 0.0
            diagnostics.append(
                StrategyDiagnostic(
                    diagnostic_time=now,
                    trader_id_ref=None,
                    market_id_ref=None,
                    category=category,
                    metric_name="category_profitability_rank",
                    metric_value=perf.total_pnl,
                    metric_json=f'{{"avg_return_pct": {perf.avg_return_pct}, "avg_slippage": {round(avg_slippage, 6)}}}',
                    notes="Category-level profitability and execution friction approximation.",
                )
            )
        return diagnostics

    def _build_signal_diagnostics(self, now: datetime) -> list[StrategyDiagnostic]:
        signals = list(self.db.scalars(select(TradeSignal)).all())
        diagnostics: list[StrategyDiagnostic] = []
        for signal in signals:
            perf = self.get_signal_performance_summary(signal.id)
            if perf.filled_orders > 0 and perf.avg_return_pct < 0:
                diagnostics.append(
                    StrategyDiagnostic(
                        diagnostic_time=now,
                        trader_id_ref=signal.trader_id,
                        market_id_ref=signal.market_id,
                        category="signals",
                        metric_name="underperforming_approved_signal",
                        metric_value=perf.avg_return_pct,
                        metric_json=f'{{"signal_id": {signal.id}, "total_pnl": {perf.total_pnl}}}',
                        notes="Signal generated filled paper execution with negative average returns.",
                    )
                )
        return diagnostics

    def _normalize_datetime(self, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
