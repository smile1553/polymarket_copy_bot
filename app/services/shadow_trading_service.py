from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import CopyTradeSizingMode, PaperOrderStatus, PaperPositionStatus, VirtualLedgerEntryType
from app.models.market import MarketOutcome
from app.models.paper import PaperFill, PaperOrder, PaperPosition
from app.models.readiness import ReadinessReport
from app.models.safety_review import SecurityReviewReport
from app.models.shadow import (
    CopyTradeConfig,
    ExternalSyncState,
    MarketOverride,
    PortfolioConfig,
    RiskConfig,
    TraderOverride,
    VirtualAccount,
    VirtualAccountSnapshot,
    VirtualLedgerEntry,
)
from app.models.trader_selection import TraderSelectionProfile, TraderSelectionState
from app.models.trader import TraderTrade
from app.schemas.shadow import (
    CopyTradeConfigResponse,
    CopyTradeConfigUpdateRequest,
    ExternalSyncStateResponse,
    MarketOverrideResponse,
    MarketOverrideUpdateRequest,
    PortfolioConfigResponse,
    PortfolioConfigUpdateRequest,
    RiskConfigResponse,
    RiskConfigUpdateRequest,
    ShadowConfigBundleResponse,
    ShadowSizingDecisionResponse,
    TraderOverrideResponse,
    TraderOverrideUpdateRequest,
    VirtualAccountResponse,
    VirtualAccountSnapshotResponse,
    VirtualLedgerEntryResponse,
)
from app.services.execution.execution_service import ExecutionService
from app.services.position_lifecycle_service import PositionLifecycleService
from app.services.trader_selection_service import TraderSelectionService


@dataclass(slots=True)
class ShadowDecision:
    eligible: bool
    reason: str
    order_amount: float = 0.0
    quantity: float = 0.0
    price: float = 0.0
    trader_override: TraderOverride | None = None
    market_override: MarketOverride | None = None


class ShadowTradingService:
    """Virtual-account shadow trading over real tracked-trader activity."""

    DEFAULT_ACCOUNT_NAME = "default-shadow-account"

    def __init__(self, db: Session):
        self.db = db
        self.execution = ExecutionService(db)
        self.selection = TraderSelectionService(db)
        self.lifecycle = PositionLifecycleService(db)

    def get_account(self) -> VirtualAccountResponse:
        account = self._default_account()
        return VirtualAccountResponse.model_validate(account)

    def list_snapshots(self) -> list[VirtualAccountSnapshotResponse]:
        account = self._default_account()
        rows = self.db.scalars(
            select(VirtualAccountSnapshot)
            .where(VirtualAccountSnapshot.virtual_account_id_ref == account.id)
            .order_by(VirtualAccountSnapshot.snapshot_time.desc())
        ).all()
        return [VirtualAccountSnapshotResponse.model_validate(item) for item in rows]

    def list_ledger(self) -> list[VirtualLedgerEntryResponse]:
        account = self._default_account()
        rows = self.db.scalars(
            select(VirtualLedgerEntry)
            .where(VirtualLedgerEntry.virtual_account_id_ref == account.id)
            .order_by(VirtualLedgerEntry.created_at.desc())
        ).all()
        return [VirtualLedgerEntryResponse.model_validate(item) for item in rows]

    def create_snapshot(self) -> VirtualAccountSnapshotResponse:
        account = self._default_account()
        self._refresh_account_metrics(account)
        self._create_snapshot(account)
        self.db.add(account)
        self.db.commit()
        snapshot = self.db.scalar(
            select(VirtualAccountSnapshot)
            .where(VirtualAccountSnapshot.virtual_account_id_ref == account.id)
            .order_by(VirtualAccountSnapshot.snapshot_time.desc(), VirtualAccountSnapshot.id.desc())
        )
        return VirtualAccountSnapshotResponse.model_validate(snapshot)

    def get_config_bundle(self) -> ShadowConfigBundleResponse:
        return ShadowConfigBundleResponse(
            portfolio=PortfolioConfigResponse.model_validate(self._active_portfolio_config()),
            risk=RiskConfigResponse.model_validate(self._active_risk_config()),
            copytrade=CopyTradeConfigResponse.model_validate(self._active_copytrade_config()),
        )

    def update_portfolio_config(self, payload: PortfolioConfigUpdateRequest) -> PortfolioConfigResponse:
        config = self._active_portfolio_config()
        self._apply_updates(config, payload)
        self.db.add(config)
        self.db.commit()
        self.db.refresh(config)
        return PortfolioConfigResponse.model_validate(config)

    def update_risk_config(self, payload: RiskConfigUpdateRequest) -> RiskConfigResponse:
        config = self._active_risk_config()
        self._apply_updates(config, payload)
        self.db.add(config)
        self.db.commit()
        self.db.refresh(config)
        return RiskConfigResponse.model_validate(config)

    def update_copytrade_config(self, payload: CopyTradeConfigUpdateRequest) -> CopyTradeConfigResponse:
        config = self._active_copytrade_config()
        self._apply_updates(config, payload)
        self.db.add(config)
        self.db.commit()
        self.db.refresh(config)
        return CopyTradeConfigResponse.model_validate(config)

    def list_trader_overrides(self) -> list[TraderOverrideResponse]:
        rows = self.db.scalars(select(TraderOverride).order_by(TraderOverride.updated_at.desc())).all()
        return [TraderOverrideResponse.model_validate(item) for item in rows]

    def update_trader_override(self, override_id: int, payload: TraderOverrideUpdateRequest) -> TraderOverrideResponse | None:
        override = self.db.get(TraderOverride, override_id)
        if override is None:
            return None
        self._apply_updates(override, payload)
        self.db.add(override)
        self.db.commit()
        self.db.refresh(override)
        return TraderOverrideResponse.model_validate(override)

    def list_market_overrides(self) -> list[MarketOverrideResponse]:
        rows = self.db.scalars(select(MarketOverride).order_by(MarketOverride.updated_at.desc())).all()
        return [MarketOverrideResponse.model_validate(item) for item in rows]

    def update_market_override(self, override_id: int, payload: MarketOverrideUpdateRequest) -> MarketOverrideResponse | None:
        override = self.db.get(MarketOverride, override_id)
        if override is None:
            return None
        self._apply_updates(override, payload)
        self.db.add(override)
        self.db.commit()
        self.db.refresh(override)
        return MarketOverrideResponse.model_validate(override)

    def sync_status(self) -> list[ExternalSyncStateResponse]:
        rows = self.db.scalars(select(ExternalSyncState).order_by(ExternalSyncState.updated_at.desc())).all()
        return [ExternalSyncStateResponse.model_validate(item) for item in rows]

    def evaluate_trade(self, trade: TraderTrade) -> ShadowSizingDecisionResponse:
        decision = self._decision_for_trade(trade)
        return ShadowSizingDecisionResponse(
            eligible=decision.eligible,
            reason=decision.reason,
            order_amount=round(decision.order_amount, 6),
            quantity=round(decision.quantity, 6),
            price=round(decision.price, 6),
        )

    def process_trade(self, trade: TraderTrade) -> bool:
        if trade.external_trade_id and self._is_processed(trade.external_trade_id):
            return False
        decision = self._decision_for_trade(trade)
        if not decision.eligible:
            self._mark_processed(trade.external_trade_id or f"trade:{trade.id}", {"skipped": True, "reason": decision.reason})
            self.db.commit()
            return False

        account = self._default_account()
        outcome = self._find_outcome(trade)
        if outcome is None:
            self._mark_processed(
                trade.external_trade_id or f"trade:{trade.id}",
                {"skipped": True, "reason": "No matching market outcome found."},
            )
            self.db.commit()
            return False
        price = decision.price
        quantity = decision.quantity
        selection_state = self.selection.active_state_for_trader(trade.trader_id)
        order = PaperOrder(
            signal_id_ref=None,
            trader_id_ref=trade.trader_id,
            market_id_ref=trade.market_id,
            outcome_id_ref=outcome.id,
            side=trade.side,
            requested_price=price,
            requested_quantity=quantity,
            effective_price=price,
            status=PaperOrderStatus.FILLED,
            execution_mode="paper",
        )
        self.db.add(order)
        self.db.flush()
        fill = PaperFill(
            paper_order_id_ref=order.id,
            fill_price=price,
            fill_quantity=quantity,
            fee=round(decision.order_amount * 0.002, 6),
            fill_time=trade.executed_at,
        )
        self.db.add(fill)
        self.db.flush()
        self._upsert_position(
            outcome,
            trade.side,
            price,
            quantity,
            source_trader_id=trade.trader_id,
            selection_state_at_open=selection_state.state if selection_state is not None else None,
        )
        notional = round(price * quantity, 6)
        fee = fill.fee
        account.cash_balance = round(account.cash_balance - notional - fee, 6)
        self._record_ledger(account, VirtualLedgerEntryType.FILL, "paper_order", order.id, -notional, {"trade_id": trade.id})
        self._record_ledger(account, VirtualLedgerEntryType.FEE, "paper_fill", fill.id, -fee, {"trade_id": trade.id})
        self._refresh_account_metrics(account)
        self._create_snapshot(account)
        self._mark_processed(
            trade.external_trade_id or f"trade:{trade.id}",
            {"processed": True, "paper_order_id": order.id, "amount": decision.order_amount},
        )
        self.db.add_all([account, order, fill])
        self.db.commit()
        return True

    def process_unhandled_trades(self, limit: int = 25) -> int:
        trades = list(
            self.db.scalars(select(TraderTrade).order_by(TraderTrade.executed_at.desc()).limit(limit)).all()
        )
        processed = 0
        for trade in trades:
            if self.process_trade(trade):
                processed += 1
        return processed

    def _decision_for_trade(self, trade: TraderTrade) -> ShadowDecision:
        account = self._default_account()
        if account.is_halted:
            return ShadowDecision(False, account.halt_reason or "Virtual account is halted.")

        selection_state = self.selection.active_state_for_trader(trade.trader_id)
        if selection_state is not None and selection_state.state != "active":
            return ShadowDecision(False, f"Trader selection state is {selection_state.state}; only active traders are followed.")
        if selection_state is None:
            active_profile = self.db.scalar(select(TraderSelectionProfile).where(TraderSelectionProfile.is_active.is_(True)))
            state_count = 0
            if active_profile is not None:
                state_count = self.db.scalar(
                    select(func.count()).select_from(TraderSelectionState).where(
                        TraderSelectionState.profile_id_ref == active_profile.id
                    )
                ) or 0
            if active_profile is not None and state_count > 0:
                return ShadowDecision(False, "Trader is not in the current active follow set.")

        trader_override = self.db.scalar(select(TraderOverride).where(TraderOverride.trader_id_ref == trade.trader_id))
        if trader_override and trader_override.disable_following:
            return ShadowDecision(False, "Trader override disables following.", trader_override=trader_override)

        market_override = self.db.scalar(select(MarketOverride).where(MarketOverride.market_id_ref == trade.market_id))
        if market_override and market_override.disable_following:
            return ShadowDecision(False, "Market override disables following.", market_override=market_override)
        outcome = self._find_outcome(trade)
        if outcome is None:
            return ShadowDecision(False, "No matching market outcome found.")
        if self.lifecycle.has_legacy_position(trade.trader_id, trade.market_id, outcome.id, trade.side):
            return ShadowDecision(False, "A legacy position already exists for this trader context; no additive follow action is allowed.")

        risk = self._active_risk_config()
        readiness = self.db.scalar(select(ReadinessReport).order_by(ReadinessReport.generated_at.desc()))
        if risk.halt_on_readiness_fail and readiness is not None and readiness.status == "fail":
            return self._halt_account(account, "Readiness fail blocks shadow trading.")
        security = self.db.scalar(select(SecurityReviewReport).order_by(SecurityReviewReport.generated_at.desc()))
        if risk.halt_on_security_warning and security is not None and security.overall_status in {"warning", "fail"}:
            return self._halt_account(account, "Security review warning blocks shadow trading.")
        if risk.halt_on_connector_health_fail and any(item.ok is False for item in self.execution.connector_health()):
            return self._halt_account(account, "Connector health failure blocks shadow trading.")
        if risk.daily_loss_limit and account.daily_pnl <= -abs(risk.daily_loss_limit):
            return self._halt_account(account, "Daily loss limit already breached.")
        if risk.max_drawdown_limit and account.max_drawdown_pct >= risk.max_drawdown_limit:
            return self._halt_account(account, "Max drawdown limit already breached.")

        copytrade = self._active_copytrade_config()
        portfolio = self._active_portfolio_config()
        raw_amount = self._base_order_amount(copytrade, account, trade)
        multiplier = trader_override.sizing_multiplier if trader_override and trader_override.is_enabled else 1.0
        order_amount = raw_amount * multiplier
        order_amount = self._apply_amount_caps(order_amount, copytrade, trader_override, market_override)
        if order_amount <= 0:
            return ShadowDecision(False, "Order amount resolved to zero after caps.")

        current_market_exposure = self._market_exposure(trade.market_id)
        current_trader_exposure = self._trader_exposure(trade.trader_id)
        total_exposure = self._total_exposure()
        open_positions = self._open_positions_count()
        if portfolio.max_open_positions and open_positions >= portfolio.max_open_positions:
            return self._halt_or_skip(account, risk, "Max open positions reached.")
        if portfolio.max_total_exposure and total_exposure + order_amount > portfolio.max_total_exposure:
            return self._halt_or_skip(account, risk, "Max total exposure would be exceeded.")
        if portfolio.max_exposure_per_market and current_market_exposure + order_amount > portfolio.max_exposure_per_market:
            return ShadowDecision(False, "Max exposure per market would be exceeded.")
        if portfolio.max_exposure_per_trader and current_trader_exposure + order_amount > portfolio.max_exposure_per_trader:
            return ShadowDecision(False, "Max exposure per trader would be exceeded.")
        if account.cash_balance < order_amount:
            return self._halt_or_skip(account, risk, "Not enough virtual cash available.")

        price = trade.price * (1 + copytrade.slippage_buffer_pct)
        price = round(min(max(price, 0.001), 0.999), 6)
        quantity = round(order_amount / max(price, 0.0001), 6)
        return ShadowDecision(
            eligible=True,
            reason="Shadow trade eligible.",
            order_amount=round(order_amount, 6),
            quantity=quantity,
            price=price,
            trader_override=trader_override,
            market_override=market_override,
        )

    def _base_order_amount(self, config: CopyTradeConfig, account: VirtualAccount, trade: TraderTrade) -> float:
        if config.sizing_mode == CopyTradeSizingMode.FIXED_AMOUNT:
            return float(config.fixed_order_amount or 0.0)
        if config.sizing_mode == CopyTradeSizingMode.PORTFOLIO_PCT:
            return round(account.equity * float(config.portfolio_pct_per_trade or 0.0), 6)
        if config.sizing_mode == CopyTradeSizingMode.SOURCE_POSITION_PCT:
            return round(trade.notional_value * float(config.source_position_pct or 0.0), 6)
        fixed_amount = float(config.fixed_order_amount or 0.0)
        portfolio_amount = account.equity * float(config.portfolio_pct_per_trade or 0.0)
        source_amount = trade.notional_value * float(config.source_position_pct or 0.0)
        return round(max(fixed_amount, portfolio_amount, source_amount), 6)

    def _apply_amount_caps(
        self,
        amount: float,
        copytrade: CopyTradeConfig,
        trader_override: TraderOverride | None,
        market_override: MarketOverride | None,
    ) -> float:
        max_caps = [value for value in [copytrade.max_order_amount, trader_override.max_order_amount_override if trader_override else None, market_override.max_order_amount_override if market_override else None] if value is not None]
        min_amount = float(copytrade.min_order_amount or 0.0)
        if max_caps:
            amount = min(amount, min(float(value) for value in max_caps))
        if amount < min_amount:
            return 0.0
        return round(amount, 6)

    def _upsert_position(
        self,
        outcome: MarketOutcome,
        side: str,
        fill_price: float,
        fill_quantity: float,
        *,
        source_trader_id: int | None,
        selection_state_at_open: str | None,
    ) -> PaperPosition:
        position = None
        if source_trader_id is not None:
            position = self.lifecycle.active_position_for_context(source_trader_id, outcome.market_id, outcome.id, side)
        if position is None:
            unrealized_pnl = self._mark_to_market_pnl(side, fill_price, float(outcome.price), fill_quantity)
            position = PaperPosition(
                market_id_ref=outcome.market_id,
                outcome_id_ref=outcome.id,
                side=side,
                quantity=fill_quantity,
                avg_entry_price=fill_price,
                realized_pnl=0.0,
                unrealized_pnl=unrealized_pnl,
                status=PaperPositionStatus.OPEN,
                opened_at=datetime.now(UTC),
            )
            self.db.add(position)
            self.db.flush()
            self.lifecycle.ensure_position_state(position, source_trader_id, selection_state_at_open)
            return position
        total_cost = (position.avg_entry_price * position.quantity) + (fill_price * fill_quantity)
        position.quantity += fill_quantity
        position.avg_entry_price = round(total_cost / max(position.quantity, 0.0001), 6)
        position.unrealized_pnl = self._mark_to_market_pnl(
            position.side,
            position.avg_entry_price,
            float(outcome.price),
            position.quantity,
        )
        self.db.add(position)
        self.db.flush()
        self.lifecycle.ensure_position_state(position, source_trader_id, selection_state_at_open)
        return position

    def _mark_to_market_pnl(self, side: str, entry_price: float, current_price: float, quantity: float) -> float:
        if side == "sell":
            return round((entry_price - current_price) * quantity, 6)
        return round((current_price - entry_price) * quantity, 6)

    def _refresh_account_metrics(self, account: VirtualAccount) -> None:
        positions = list(self.db.scalars(select(PaperPosition)).all())
        unrealized = round(sum(item.unrealized_pnl for item in positions), 6)
        realized = round(sum(item.realized_pnl for item in positions), 6)
        account.unrealized_pnl = unrealized
        account.realized_pnl = realized
        account.equity = round(account.cash_balance + account.reserved_balance + unrealized, 6)
        drawdown = 0.0
        if account.starting_capital > 0:
            drawdown = max(0.0, (account.starting_capital - account.equity) / account.starting_capital)
        account.max_drawdown_pct = max(account.max_drawdown_pct, round(drawdown, 6))
        account.daily_pnl = round(realized + unrealized, 6)

    def _record_ledger(
        self,
        account: VirtualAccount,
        entry_type: str,
        reference_type: str,
        reference_id: int | None,
        amount: float,
        metadata: dict[str, object],
    ) -> None:
        self.db.add(
            VirtualLedgerEntry(
                virtual_account_id_ref=account.id,
                entry_type=entry_type,
                reference_type=reference_type,
                reference_id=reference_id,
                amount=amount,
                balance_after=round(account.cash_balance, 6),
                metadata_json=json.dumps(metadata),
            )
        )

    def _create_snapshot(self, account: VirtualAccount) -> None:
        self.db.add(
            VirtualAccountSnapshot(
                virtual_account_id_ref=account.id,
                snapshot_time=datetime.now(UTC),
                cash_balance=account.cash_balance,
                reserved_balance=account.reserved_balance,
                equity=account.equity,
                realized_pnl=account.realized_pnl,
                unrealized_pnl=account.unrealized_pnl,
                drawdown_pct=account.max_drawdown_pct,
                daily_pnl=account.daily_pnl,
                open_positions_count=self._open_positions_count(),
            )
        )

    def _halt_account(self, account: VirtualAccount, reason: str) -> ShadowDecision:
        account.is_halted = True
        account.halt_reason = reason
        self.db.add(account)
        self._record_ledger(account, VirtualLedgerEntryType.HALT, "virtual_account", account.id, 0.0, {"reason": reason})
        return ShadowDecision(False, reason)

    def _halt_or_skip(self, account: VirtualAccount, risk: RiskConfig, reason: str) -> ShadowDecision:
        if risk.auto_stop_on_limit_breach:
            return self._halt_account(account, reason)
        return ShadowDecision(False, reason)

    def _default_account(self) -> VirtualAccount:
        account = self.db.scalar(select(VirtualAccount).order_by(VirtualAccount.created_at.asc()))
        if account is None:
            portfolio = self._active_portfolio_config()
            account = VirtualAccount(
                name=self.DEFAULT_ACCOUNT_NAME,
                base_currency="USDC",
                starting_capital=portfolio.starting_capital,
                cash_balance=portfolio.starting_capital,
                reserved_balance=0.0,
                equity=portfolio.starting_capital,
                realized_pnl=0.0,
                unrealized_pnl=0.0,
                max_drawdown_pct=0.0,
                daily_pnl=0.0,
                is_halted=False,
            )
            self.db.add(account)
            self.db.flush()
            self._record_ledger(account, VirtualLedgerEntryType.DEPOSIT, "virtual_account", account.id, account.starting_capital, {"seeded": True})
            self.db.commit()
            self.db.refresh(account)
        return account

    def _active_portfolio_config(self) -> PortfolioConfig:
        config = self.db.scalar(select(PortfolioConfig).where(PortfolioConfig.is_active.is_(True)))
        if config is None:
            config = PortfolioConfig(
                name="default-portfolio",
                is_active=True,
                starting_capital=1000.0,
                max_total_exposure=800.0,
                max_open_positions=5,
                max_exposure_per_market=250.0,
                max_exposure_per_trader=300.0,
            )
            self.db.add(config)
            self.db.commit()
            self.db.refresh(config)
        return config

    def _active_risk_config(self) -> RiskConfig:
        config = self.db.scalar(select(RiskConfig).where(RiskConfig.is_active.is_(True)))
        if config is None:
            config = RiskConfig(
                name="default-risk",
                is_active=True,
                daily_loss_limit=100.0,
                max_drawdown_limit=0.2,
                max_consecutive_losses=3,
                halt_on_security_warning=True,
                halt_on_readiness_fail=True,
                halt_on_connector_health_fail=True,
                auto_stop_on_limit_breach=True,
            )
            self.db.add(config)
            self.db.commit()
            self.db.refresh(config)
        return config

    def _active_copytrade_config(self) -> CopyTradeConfig:
        config = self.db.scalar(select(CopyTradeConfig).where(CopyTradeConfig.is_active.is_(True)))
        if config is None:
            config = CopyTradeConfig(
                name="default-copytrade",
                is_active=True,
                sizing_mode=CopyTradeSizingMode.FIXED_AMOUNT,
                fixed_order_amount=50.0,
                portfolio_pct_per_trade=0.05,
                source_position_pct=0.25,
                max_order_amount=100.0,
                min_order_amount=10.0,
                slippage_buffer_pct=0.01,
                follow_delay_ms=1500,
            )
            self.db.add(config)
            self.db.commit()
            self.db.refresh(config)
        return config

    def _apply_updates(self, model, payload) -> None:
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(model, field, value)

    def _is_processed(self, entity_key: str) -> bool:
        state = self.db.scalar(
            select(ExternalSyncState).where(
                ExternalSyncState.source_name == "shadow",
                ExternalSyncState.entity_type == "trade_process",
                ExternalSyncState.entity_key == entity_key,
            )
        )
        return state is not None

    def _mark_processed(self, entity_key: str, payload: dict[str, object]) -> None:
        state = self.db.scalar(
            select(ExternalSyncState).where(
                ExternalSyncState.source_name == "shadow",
                ExternalSyncState.entity_type == "trade_process",
                ExternalSyncState.entity_key == entity_key,
            )
        )
        if state is None:
            state = ExternalSyncState(source_name="shadow", entity_type="trade_process", entity_key=entity_key)
        state.last_synced_at = datetime.now(UTC)
        state.cursor_json = json.dumps(payload)
        self.db.add(state)

    def _total_exposure(self) -> float:
        rows = self.db.scalars(select(PaperPosition).where(PaperPosition.status == PaperPositionStatus.OPEN)).all()
        return round(sum(item.quantity * item.avg_entry_price for item in rows), 6)

    def _market_exposure(self, market_id: int | None) -> float:
        if market_id is None:
            return 0.0
        rows = self.db.scalars(
            select(PaperPosition).where(PaperPosition.market_id_ref == market_id, PaperPosition.status == PaperPositionStatus.OPEN)
        ).all()
        return round(sum(item.quantity * item.avg_entry_price for item in rows), 6)

    def _trader_exposure(self, trader_id: int | None) -> float:
        if trader_id is None:
            return 0.0
        rows = self.db.scalars(
            select(PaperOrder).where(PaperOrder.trader_id_ref == trader_id, PaperOrder.status == PaperOrderStatus.FILLED)
        ).all()
        return round(sum((item.effective_price or 0.0) * (item.requested_quantity or 0.0) for item in rows), 6)

    def _open_positions_count(self) -> int:
        return self.db.query(PaperPosition).filter(PaperPosition.status == PaperPositionStatus.OPEN).count()

    def _find_outcome(self, trade: TraderTrade) -> MarketOutcome | None:
        outcomes = list(
            self.db.scalars(select(MarketOutcome).where(MarketOutcome.market_id == trade.market_id)).all()
        )
        for outcome in outcomes:
            if outcome.outcome_name.lower() == trade.outcome_name.lower():
                return outcome
        return outcomes[0] if outcomes else None
