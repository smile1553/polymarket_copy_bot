from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import LegacyExitMode, PositionExitEventType, PositionLifecycleStateType, VirtualLedgerEntryType
from app.models.market import Market, MarketOutcome
from app.models.paper import PaperFill, PaperOrder, PaperPosition
from app.models.position_lifecycle import PositionLifecycleState
from app.models.shadow import MarketOverride, VirtualAccount
from app.schemas.shadow import PositionLifecycleSyncResponse
from app.services.position_lifecycle_service import PositionLifecycleService
from app.services.shadow_trading_service import ShadowTradingService


class ExitPolicyService:
    """Deterministic legacy-position exit evaluation over non-live paper/shadow state."""

    def __init__(self, db: Session):
        self.db = db
        self.lifecycle = PositionLifecycleService(db)
        self.shadow = ShadowTradingService(db)

    def evaluate(self, now: datetime | None = None) -> PositionLifecycleSyncResponse:
        now = self._normalize_dt(now or datetime.now(UTC))
        sync_summary = self.lifecycle.sync_lifecycle_states(now)
        closed_count = 0
        forced_close_count = 0
        skipped_count = 0
        policy = self.lifecycle._active_policy()
        account = self.db.scalar(select(VirtualAccount).order_by(VirtualAccount.created_at.asc())) or self.shadow._default_account()
        rows = list(
            self.db.scalars(
                select(PositionLifecycleState)
                .where(
                    PositionLifecycleState.lifecycle_state.in_(
                        [
                            PositionLifecycleStateType.LEGACY,
                            PositionLifecycleStateType.CLOSING,
                        ]
                    ),
                    PositionLifecycleState.managed_by_exit_policy.is_(True),
                )
                .order_by(PositionLifecycleState.became_legacy_at.asc().nullsfirst(), PositionLifecycleState.id.asc())
            ).all()
        )
        legacy_rows = [row for row in rows if self._position_open(row.paper_position_id_ref)]
        for index, state in enumerate(legacy_rows, start=1):
            position = self.db.get(PaperPosition, state.paper_position_id_ref)
            if position is None or position.status != "open":
                continue
            close_reason, forced = self._close_decision(policy, state, position, account, now, legacy_index=index)
            if close_reason is None:
                skipped_count += 1
                continue
            closed = self._close_position(position, state, close_reason, forced, now)
            if closed:
                closed_count += 1
                if forced:
                    forced_close_count += 1
            else:
                skipped_count += 1
        self.db.commit()
        return PositionLifecycleSyncResponse(
            active_follow_count=sync_summary["active_follow_count"],
            legacy_count=self.lifecycle._count_states(PositionLifecycleStateType.LEGACY),
            transitioned_to_legacy=sync_summary["transitioned_to_legacy"],
            forced_close_count=forced_close_count,
            closed_count=closed_count,
            skipped_count=skipped_count,
        )

    def _close_decision(
        self,
        policy,
        state: PositionLifecycleState,
        position: PaperPosition,
        account: VirtualAccount,
        now: datetime,
        *,
        legacy_index: int,
    ) -> tuple[str | None, bool]:
        market = self.db.get(Market, position.market_id_ref) if position.market_id_ref is not None else None
        market_override = self.db.scalar(select(MarketOverride).where(MarketOverride.market_id_ref == position.market_id_ref))

        if policy.force_close_on_halt and account.is_halted:
            return "account_halted", True
        if policy.force_close_on_market_disable and (
            (market is not None and market.status != "active")
            or (market_override is not None and market_override.disable_following)
        ):
            return "market_disabled", True
        if policy.force_close_on_rotation:
            return "force_close_on_rotation", True
        if policy.legacy_exit_mode == LegacyExitMode.HOLD_UNTIL_RESOLUTION:
            if market is not None and market.status != "active":
                return "market_resolved", False
            return None, False
        if policy.legacy_exit_mode == LegacyExitMode.IMMEDIATE_SHADOW_CLOSE:
            return "immediate_shadow_close", False
        if policy.legacy_exit_mode == LegacyExitMode.TIMED_EXIT:
            if state.became_legacy_at is not None and now >= self._normalize_dt(state.became_legacy_at) + timedelta(hours=int(policy.timed_exit_hours or 0)):
                return "timed_exit", False
            return None, False
        if policy.legacy_exit_mode == LegacyExitMode.PNL_THRESHOLD:
            pnl_pct = self._position_pnl_pct(position)
            if policy.profit_take_pct is not None and pnl_pct >= float(policy.profit_take_pct):
                return "profit_take_pct", False
            if policy.stop_loss_pct is not None and pnl_pct <= -abs(float(policy.stop_loss_pct)):
                return "stop_loss_pct", False
            return None, False
        if policy.legacy_exit_mode == LegacyExitMode.RISK_FORCED:
            if policy.max_legacy_positions and legacy_index > int(policy.max_legacy_positions):
                return "max_legacy_positions", True
            if account.is_halted:
                return "risk_forced_halt", True
        return None, False

    def _close_position(self, position: PaperPosition, state: PositionLifecycleState, reason: str, forced: bool, now: datetime) -> bool:
        outcome = self.db.get(MarketOutcome, position.outcome_id_ref) if position.outcome_id_ref is not None else None
        if outcome is None or outcome.price is None:
            self.lifecycle.record_event(
                position.id,
                PositionExitEventType.FORCED_CLOSE_SKIPPED,
                "想要關掉 legacy position，但現在拿不到可用價格。",
                {"close_reason": reason},
                created_at=now,
            )
            return False
        account = self.db.scalar(select(VirtualAccount).order_by(VirtualAccount.created_at.asc())) or self.shadow._default_account()
        price = round(float(outcome.price), 6)
        quantity = float(position.quantity)
        fee = round(price * quantity * 0.002, 6)
        proceeds = round(price * quantity, 6)
        self.lifecycle.record_event(
            position.id,
            PositionExitEventType.CLOSE_TRIGGERED,
            f"legacy position 觸發 exit policy：{reason}",
            {"forced": forced, "price": price, "quantity": quantity},
            created_at=now,
        )
        opposite_side = "sell" if position.side == "buy" else "buy"
        order = PaperOrder(
            signal_id_ref=None,
            trader_id_ref=state.source_trader_id_ref,
            market_id_ref=position.market_id_ref,
            outcome_id_ref=position.outcome_id_ref,
            side=opposite_side,
            requested_price=price,
            requested_quantity=quantity,
            effective_price=price,
            status="filled",
            execution_mode="paper",
        )
        self.db.add(order)
        self.db.flush()
        fill = PaperFill(
            paper_order_id_ref=order.id,
            fill_price=price,
            fill_quantity=quantity,
            fee=fee,
            fill_time=now,
        )
        self.db.add(fill)
        account.cash_balance = round(account.cash_balance + proceeds - fee, 6)
        gross_pnl = (position.avg_entry_price - price) * quantity if position.side == "sell" else (price - position.avg_entry_price) * quantity
        realized_delta = round(gross_pnl - fee, 6)
        position.realized_pnl = round(position.realized_pnl + realized_delta, 6)
        position.unrealized_pnl = 0.0
        position.quantity = 0.0
        position.status = "closed"
        position.closed_at = now
        state.lifecycle_state = PositionLifecycleStateType.FORCED_CLOSED if forced else PositionLifecycleStateType.CLOSED
        state.close_policy_reason = reason
        self.shadow._record_ledger(account, VirtualLedgerEntryType.FILL, "paper_order", order.id, proceeds, {"legacy_exit": True, "position_id": position.id})
        self.shadow._record_ledger(account, VirtualLedgerEntryType.FEE, "paper_fill", fill.id, -fee, {"legacy_exit": True, "position_id": position.id})
        self.shadow._refresh_account_metrics(account)
        self.shadow._create_snapshot(account)
        self.db.add_all([account, position, state, order, fill])
        self.lifecycle.record_event(
            position.id,
            PositionExitEventType.SHADOW_CLOSED,
            f"legacy position 已用 paper/shadow 方式關閉：{reason}",
            {"forced": forced, "realized_delta": realized_delta, "paper_order_id": order.id},
            created_at=now,
        )
        return True

    def _position_pnl_pct(self, position: PaperPosition) -> float:
        basis = position.avg_entry_price * max(position.quantity, 0.0)
        if basis <= 0:
            return 0.0
        return float(position.unrealized_pnl) / basis

    def _position_open(self, position_id: int) -> bool:
        position = self.db.get(PaperPosition, position_id)
        return position is not None and position.status == "open"

    def _normalize_dt(self, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value
