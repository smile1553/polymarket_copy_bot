from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.trader import Trader, TraderSnapshot, TraderTrade


class TraderScoringService:
    """Calculates trader-level scoring and rolling snapshot analytics."""

    def __init__(self, db: Session):
        self.db = db

    def refresh_score(self, trader: Trader) -> Trader:
        now = datetime.now(UTC)
        trade_count = self.db.scalar(
            select(func.count()).select_from(TraderTrade).where(TraderTrade.trader_id == trader.id)
        ) or 0
        realized_total = self.db.scalar(
            select(func.coalesce(func.sum(TraderTrade.realized_pnl), 0.0)).where(TraderTrade.trader_id == trader.id)
        ) or 0.0
        volume_total = self.db.scalar(
            select(func.coalesce(func.sum(TraderTrade.notional_value), 0.0)).where(TraderTrade.trader_id == trader.id)
        ) or 0.0
        win_count = self.db.scalar(
            select(func.count())
            .select_from(TraderTrade)
            .where(TraderTrade.trader_id == trader.id, TraderTrade.realized_pnl > 0)
        ) or 0
        last_trade_at = self.db.scalar(
            select(func.max(TraderTrade.executed_at)).where(TraderTrade.trader_id == trader.id)
        )

        roi_7d, win_rate_7d, recent_count_7d = self._window_metrics(trader.id, now - timedelta(days=7))
        roi_30d, win_rate_30d, recent_count_30d = self._window_metrics(trader.id, now - timedelta(days=30))
        score_decay_factor = self._calculate_decay_factor(last_trade_at, now)

        trader.total_volume = float(volume_total)
        trader.win_rate = float((win_count / trade_count) if trade_count else 0.0)
        trader.last_trade_at = last_trade_at
        base_score = (trader.win_rate * 60.0) + min(trader.total_volume / 1000.0, 25.0) + realized_total
        trader.score = round(base_score * score_decay_factor, 4)
        self.db.add(trader)
        self.db.flush()

        snapshot = TraderSnapshot(
            trader_id=trader.id,
            realized_pnl=float(realized_total),
            unrealized_pnl=0.0,
            win_rate=trader.win_rate,
            average_position_size=float((volume_total / trade_count) if trade_count else 0.0),
            open_positions=0,
            score=trader.score,
            roi_7d=roi_7d,
            roi_30d=roi_30d,
            win_rate_7d=win_rate_7d,
            win_rate_30d=win_rate_30d,
            recent_trade_count=recent_count_30d,
            score_decay_factor=score_decay_factor,
            last_trade_at=last_trade_at,
        )
        self.db.add(snapshot)
        self.db.commit()
        self.db.refresh(trader)
        return trader

    def _window_metrics(self, trader_id: int, since: datetime) -> tuple[float, float, int]:
        volume_total = self.db.scalar(
            select(func.coalesce(func.sum(TraderTrade.notional_value), 0.0)).where(
                TraderTrade.trader_id == trader_id,
                TraderTrade.executed_at >= since,
            )
        ) or 0.0
        pnl_total = self.db.scalar(
            select(func.coalesce(func.sum(TraderTrade.realized_pnl), 0.0)).where(
                TraderTrade.trader_id == trader_id,
                TraderTrade.executed_at >= since,
            )
        ) or 0.0
        trade_count = self.db.scalar(
            select(func.count()).select_from(TraderTrade).where(
                TraderTrade.trader_id == trader_id,
                TraderTrade.executed_at >= since,
            )
        ) or 0
        win_count = self.db.scalar(
            select(func.count()).select_from(TraderTrade).where(
                TraderTrade.trader_id == trader_id,
                TraderTrade.executed_at >= since,
                TraderTrade.realized_pnl > 0,
            )
        ) or 0
        roi = float((pnl_total / volume_total) if volume_total else 0.0)
        win_rate = float((win_count / trade_count) if trade_count else 0.0)
        return roi, win_rate, int(trade_count)

    def _calculate_decay_factor(self, last_trade_at: datetime | None, now: datetime) -> float:
        if last_trade_at is None:
            return 0.5
        age_days = max((now - last_trade_at).total_seconds() / 86400.0, 0.0)
        return round(max(0.35, 1.0 - (age_days / 60.0)), 4)
