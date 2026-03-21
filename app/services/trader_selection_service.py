from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import TraderRotationTriggerType, TraderSelectionStateType
from app.models.market import Market
from app.models.paper import PaperOrder
from app.models.shadow import CopyTradeConfig
from app.models.trade_signal import TradeSignal
from app.models.trader import Trader, TraderSnapshot, TraderTrade
from app.models.trader_selection import TraderRotationEvent, TraderSelectionProfile, TraderSelectionState
from app.schemas.shadow import (
    TraderRotationEventResponse,
    TraderSelectionEvaluationResponse,
    TraderSelectionProfileResponse,
    TraderSelectionProfileUpdateRequest,
    TraderSelectionStateDetailResponse,
    TraderSelectionStateResponse,
)
from app.schemas.trader import TraderResponse


@dataclass(slots=True)
class TraderEvaluation:
    trader: Trader
    score: float
    components: dict[str, float | int | bool | str]
    state: str
    trigger_type: str
    reason: str
    hard_block: bool = False


class TraderSelectionService:
    """Explainable trader ranking and stable active-follow-set rotation."""

    DEFAULT_PROFILE_NAME = "default-selection-profile"

    def __init__(self, db: Session):
        self.db = db

    def get_profile(self) -> TraderSelectionProfileResponse:
        return TraderSelectionProfileResponse.model_validate(self._active_profile())

    def update_profile(self, payload: TraderSelectionProfileUpdateRequest) -> TraderSelectionProfileResponse:
        profile = self._active_profile()
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(profile, field, value)
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(profile)
        return TraderSelectionProfileResponse.model_validate(profile)

    def list_states(self, state: str | None = None, trader_id: int | None = None, score_min: float | None = None) -> list[TraderSelectionStateDetailResponse]:
        profile = self._active_profile()
        stmt = select(TraderSelectionState).where(TraderSelectionState.profile_id_ref == profile.id).order_by(
            TraderSelectionState.score.desc(), TraderSelectionState.updated_at.desc()
        )
        if state is not None:
            stmt = stmt.where(TraderSelectionState.state == state)
        if trader_id is not None:
            stmt = stmt.where(TraderSelectionState.trader_id_ref == trader_id)
        if score_min is not None:
            stmt = stmt.where(TraderSelectionState.score >= score_min)
        rows = list(self.db.scalars(stmt).all())
        return [self._state_detail_response(item) for item in rows]

    def get_state(self, trader_id: int) -> TraderSelectionStateDetailResponse | None:
        profile = self._active_profile()
        state = self.db.scalar(
            select(TraderSelectionState).where(
                TraderSelectionState.profile_id_ref == profile.id,
                TraderSelectionState.trader_id_ref == trader_id,
            )
        )
        if state is None:
            return None
        return self._state_detail_response(state)

    def list_events(
        self,
        trader_id: int | None = None,
        state: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list[TraderRotationEventResponse]:
        profile = self._active_profile()
        stmt = select(TraderRotationEvent).where(TraderRotationEvent.profile_id_ref == profile.id).order_by(
            TraderRotationEvent.created_at.desc()
        )
        if trader_id is not None:
            stmt = stmt.where(TraderRotationEvent.trader_id_ref == trader_id)
        if state is not None:
            stmt = stmt.where(TraderRotationEvent.new_state == state)
        if date_from is not None:
            stmt = stmt.where(TraderRotationEvent.created_at >= date_from)
        if date_to is not None:
            stmt = stmt.where(TraderRotationEvent.created_at <= date_to)
        rows = list(self.db.scalars(stmt).all())
        return [TraderRotationEventResponse.model_validate(item) for item in rows]

    def evaluate_all(self) -> TraderSelectionEvaluationResponse:
        profile = self._active_profile()
        traders = list(self.db.scalars(select(Trader).order_by(Trader.score.desc(), Trader.id.asc())).all())
        now = datetime.now(UTC)
        evaluations = [self._evaluate_trader(trader, profile, now) for trader in traders]
        active_candidates = [item for item in evaluations if item.state == TraderSelectionStateType.ACTIVE]
        active_candidates.sort(key=lambda item: (-item.score, item.trader.id))
        active_ids = {item.trader.id for item in active_candidates[: max(profile.max_active_traders, 0)]}

        changed_count = 0
        counts = {
            TraderSelectionStateType.ACTIVE: 0,
            TraderSelectionStateType.WATCHLIST: 0,
            TraderSelectionStateType.DISABLED: 0,
            TraderSelectionStateType.IGNORED: 0,
        }
        for evaluation in evaluations:
            target_state = evaluation.state
            trigger_type = evaluation.trigger_type
            reason = evaluation.reason
            if target_state == TraderSelectionStateType.ACTIVE and evaluation.trader.id not in active_ids:
                target_state = TraderSelectionStateType.WATCHLIST
                trigger_type = TraderRotationTriggerType.SCORE_DROP
                reason = "分數還可以，但這次沒有擠進 active follow set。"
            state_changed = self._persist_state(profile, evaluation, target_state, trigger_type, reason, now)
            if state_changed:
                changed_count += 1
            counts[target_state] += 1

        self.db.commit()
        from app.services.position_lifecycle_service import PositionLifecycleService

        PositionLifecycleService(self.db).sync_lifecycle_states(now)
        self.db.refresh(profile)
        return TraderSelectionEvaluationResponse(
            profile=TraderSelectionProfileResponse.model_validate(profile),
            active_count=counts[TraderSelectionStateType.ACTIVE],
            watchlist_count=counts[TraderSelectionStateType.WATCHLIST],
            disabled_count=counts[TraderSelectionStateType.DISABLED],
            ignored_count=counts[TraderSelectionStateType.IGNORED],
            changed_count=changed_count,
            active_trader_ids=sorted(active_ids),
        )

    def active_state_for_trader(self, trader_id: int) -> TraderSelectionState | None:
        profile = self.db.scalar(select(TraderSelectionProfile).where(TraderSelectionProfile.is_active.is_(True)))
        if profile is None:
            return None
        return self.db.scalar(
            select(TraderSelectionState).where(
                TraderSelectionState.profile_id_ref == profile.id,
                TraderSelectionState.trader_id_ref == trader_id,
            )
        )

    def _evaluate_trader(self, trader: Trader, profile: TraderSelectionProfile, now: datetime) -> TraderEvaluation:
        if not trader.tracking_enabled:
            return TraderEvaluation(
                trader=trader,
                score=0.0,
                components={"tracking_enabled": False},
                state=TraderSelectionStateType.IGNORED,
                trigger_type=TraderRotationTriggerType.SCORE_DROP,
                reason="這個 trader 目前沒有在追蹤名單內。",
                hard_block=True,
            )
        snapshot = self._latest_snapshot(trader.id)
        if snapshot is None:
            return TraderEvaluation(
                trader=trader,
                score=0.0,
                components={"missing_snapshot": True},
                state=TraderSelectionStateType.WATCHLIST,
                trigger_type=TraderRotationTriggerType.SCORE_DROP,
                reason="還沒有足夠的 trader analytics snapshot。",
            )

        staleness_hours = self._staleness_hours(snapshot.last_trade_at, now)
        drawdown_pct = self._approximate_drawdown_pct(trader.id)
        shadow_return_pct, shadow_trade_count = self._shadow_performance(trader.id)
        avg_delay_ms = self._average_delay_ms(trader.id)
        specialization_share = self._specialization_share(trader.id)

        base_score = min(max(trader.score, 0.0), 100.0)
        base_component = round(base_score * 0.35, 4)
        roi_7d_component = round(self._clip(snapshot.roi_7d, -0.1, 0.15) * (15 / 0.15), 4)
        win_rate_component = round(max(min(snapshot.win_rate_7d, 1.0), 0.0) * 18.0, 4)
        trade_count_component = round(min(snapshot.recent_trade_count / max(profile.min_recent_trades, 1), 2.0) * 7.0, 4)
        recency_component = round(max(0.0, 1 - (staleness_hours / max(profile.max_allowed_staleness_hours, 1))) * 10.0, 4)
        shadow_weight = 12.0 if profile.prefer_shadow_performance else 6.0
        shadow_component = round(self._clip(shadow_return_pct, -0.15, 0.15) * (shadow_weight / 0.15), 4)
        delay_component = round(max(0.0, 1 - min(avg_delay_ms, 10_000) / 10_000) * 5.0, 4)
        specialization_component = round(specialization_share * 3.0, 4)
        drawdown_penalty = round(max(0.0, drawdown_pct - profile.max_drawdown_threshold) * 40.0, 4)

        final_score = round(
            max(
                0.0,
                min(
                    100.0,
                    base_component
                    + roi_7d_component
                    + win_rate_component
                    + trade_count_component
                    + recency_component
                    + shadow_component
                    + delay_component
                    + specialization_component
                    - drawdown_penalty,
                ),
            ),
            4,
        )
        components = {
            "base_score": round(base_score, 4),
            "roi_7d": round(snapshot.roi_7d, 6),
            "roi_30d": round(snapshot.roi_30d, 6),
            "win_rate_7d": round(snapshot.win_rate_7d, 6),
            "win_rate_30d": round(snapshot.win_rate_30d, 6),
            "recent_trade_count": snapshot.recent_trade_count,
            "drawdown_pct": round(drawdown_pct, 6),
            "staleness_hours": round(staleness_hours, 2),
            "shadow_return_pct": round(shadow_return_pct, 6),
            "shadow_trade_count": shadow_trade_count,
            "avg_delay_ms": round(avg_delay_ms, 2),
            "specialization_share": round(specialization_share, 6),
            "final_score": final_score,
        }

        if staleness_hours > profile.max_allowed_staleness_hours:
            return TraderEvaluation(
                trader=trader,
                score=final_score,
                components=components,
                state=TraderSelectionStateType.DISABLED,
                trigger_type=TraderRotationTriggerType.STALE,
                reason="最近太久沒動，先從 active follow set 拿掉。",
                hard_block=True,
            )
        if drawdown_pct > profile.max_drawdown_threshold:
            return TraderEvaluation(
                trader=trader,
                score=final_score,
                components=components,
                state=TraderSelectionStateType.DISABLED,
                trigger_type=TraderRotationTriggerType.DRAWDOWN,
                reason="近期回撤太大，先停用避免 shadow mode 跟著受傷。",
                hard_block=True,
            )
        if shadow_trade_count >= 2 and shadow_return_pct < -0.05:
            return TraderEvaluation(
                trader=trader,
                score=final_score,
                components=components,
                state=TraderSelectionStateType.DISABLED,
                trigger_type=TraderRotationTriggerType.SHADOW_UNDERPERFORMANCE,
                reason="shadow mode 表現持續偏弱，先停用觀察。",
                hard_block=True,
            )

        if (
            final_score >= profile.min_score_to_follow
            and snapshot.recent_trade_count >= profile.min_recent_trades
            and snapshot.win_rate_7d >= profile.min_win_rate_7d
            and snapshot.roi_7d >= profile.min_roi_7d
        ):
            return TraderEvaluation(
                trader=trader,
                score=final_score,
                components=components,
                state=TraderSelectionStateType.ACTIVE,
                trigger_type=TraderRotationTriggerType.SCORE_UPGRADE,
                reason="最近表現、交易密度和 shadow relevance 都還夠，適合放進 active follow set。",
            )
        return TraderEvaluation(
            trader=trader,
            score=final_score,
            components=components,
            state=TraderSelectionStateType.WATCHLIST,
            trigger_type=TraderRotationTriggerType.SCORE_DROP,
            reason="目前還值得看，但條件還不夠穩，不先放進 active。",
        )

    def _persist_state(
        self,
        profile: TraderSelectionProfile,
        evaluation: TraderEvaluation,
        target_state: str,
        trigger_type: str,
        reason: str,
        now: datetime,
    ) -> bool:
        state = self.db.scalar(
            select(TraderSelectionState).where(
                TraderSelectionState.profile_id_ref == profile.id,
                TraderSelectionState.trader_id_ref == evaluation.trader.id,
            )
        )
        previous_state = state.state if state else None
        if state is None:
            state = TraderSelectionState(trader_id_ref=evaluation.trader.id, profile_id_ref=profile.id)

        if (
            previous_state == TraderSelectionStateType.ACTIVE
            and target_state == TraderSelectionStateType.WATCHLIST
            and state.cooldown_until is not None
            and self._normalized_datetime(state.cooldown_until) > now
            and trigger_type == TraderRotationTriggerType.SCORE_DROP
        ):
            target_state = previous_state
            reason = f"{reason} 目前還在 rotation cooldown 內，先維持 active。"

        changed = previous_state != target_state
        state.state = target_state
        state.score = evaluation.score
        state.score_components_json = json.dumps(evaluation.components)
        state.selection_reason = reason
        state.last_evaluated_at = now
        if changed:
            state.last_state_changed_at = now
            state.cooldown_until = now + timedelta(hours=profile.rotation_cooldown_hours)
            self.db.add(
                TraderRotationEvent(
                    trader_id_ref=evaluation.trader.id,
                    profile_id_ref=profile.id,
                    previous_state=previous_state,
                    new_state=target_state,
                    trigger_type=trigger_type,
                    reason=reason,
                    details_json=json.dumps(evaluation.components),
                    created_at=now,
                )
            )
        self.db.add(state)
        return changed

    def _active_profile(self) -> TraderSelectionProfile:
        profile = self.db.scalar(select(TraderSelectionProfile).where(TraderSelectionProfile.is_active.is_(True)))
        if profile is None:
            profile = TraderSelectionProfile(
                name=self.DEFAULT_PROFILE_NAME,
                is_active=True,
                min_score_to_follow=55.0,
                min_recent_trades=3,
                min_win_rate_7d=0.45,
                min_roi_7d=0.0,
                max_drawdown_threshold=0.35,
                max_allowed_staleness_hours=72,
                max_active_traders=3,
                rotation_cooldown_hours=12,
                prefer_shadow_performance=True,
            )
            self.db.add(profile)
            self.db.commit()
            self.db.refresh(profile)
        return profile

    def _latest_snapshot(self, trader_id: int) -> TraderSnapshot | None:
        return self.db.scalar(
            select(TraderSnapshot)
            .where(TraderSnapshot.trader_id == trader_id)
            .order_by(TraderSnapshot.snapshot_time.desc(), TraderSnapshot.id.desc())
        )

    def _shadow_performance(self, trader_id: int) -> tuple[float, int]:
        rows = list(
            self.db.scalars(
                select(PaperOrder).where(
                    PaperOrder.trader_id_ref == trader_id,
                    PaperOrder.status == "filled",
                    PaperOrder.effective_price.is_not(None),
                    PaperOrder.requested_quantity.is_not(None),
                )
            ).all()
        )
        if not rows:
            return 0.0, 0
        pnl = 0.0
        notional = 0.0
        for row in rows:
            current_price = row.outcome.price if row.outcome and row.outcome.price is not None else row.effective_price or 0.0
            effective_price = row.effective_price or 0.0
            quantity = row.requested_quantity or 0.0
            direction = 1.0 if row.side == "buy" else -1.0
            pnl += (current_price - effective_price) * quantity * direction
            notional += abs(effective_price * quantity)
        return (round((pnl / notional) if notional else 0.0, 6), len(rows))

    def _average_delay_ms(self, trader_id: int) -> float:
        value = self.db.scalar(select(func.avg(TradeSignal.delay_ms)).where(TradeSignal.trader_id == trader_id))
        return float(value or 0.0)

    def _specialization_share(self, trader_id: int) -> float:
        rows = list(
            self.db.execute(
                select(Market.category, func.count(TraderTrade.id))
                .join(TraderTrade, TraderTrade.market_id == Market.id)
                .where(TraderTrade.trader_id == trader_id)
                .group_by(Market.category)
            ).all()
        )
        total = sum(count for _, count in rows)
        if total == 0:
            return 0.0
        return max(count / total for _, count in rows)

    def _approximate_drawdown_pct(self, trader_id: int) -> float:
        trades = list(
            self.db.scalars(select(TraderTrade).where(TraderTrade.trader_id == trader_id).order_by(TraderTrade.executed_at.asc()))
            .all()
        )
        cumulative = 0.0
        peak = 0.0
        max_drawdown = 0.0
        for trade in trades:
            cumulative += float(trade.realized_pnl or 0.0)
            peak = max(peak, cumulative)
            base = peak if peak > 0 else max(abs(cumulative), 1.0)
            max_drawdown = max(max_drawdown, (peak - cumulative) / base if base else 0.0)
        return round(max_drawdown, 6)

    def _staleness_hours(self, last_trade_at: datetime | None, now: datetime) -> float:
        if last_trade_at is None:
            return 9_999.0
        last_trade_at = self._normalized_datetime(last_trade_at)
        return max((now - last_trade_at).total_seconds() / 3600.0, 0.0)

    def _clip(self, value: float, lower: float, upper: float) -> float:
        return min(max(value, lower), upper)

    def _normalized_datetime(self, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value

    def _state_detail_response(self, state: TraderSelectionState) -> TraderSelectionStateDetailResponse:
        trader = TraderResponse.model_validate(state.trader)
        return TraderSelectionStateDetailResponse(**TraderSelectionStateResponse.model_validate(state).model_dump(), trader=trader)
