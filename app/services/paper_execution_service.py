from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import (
    ApprovalDecisionType,
    ControlStatus,
    ExecutionMode,
    PaperOrderStatus,
    PaperPositionStatus,
    RiskSeverity,
    SignalWorkflowStatus,
)
from app.models.market import MarketOutcome
from app.models.paper import ApprovalEvent, PaperFill, PaperOrder, PaperPosition
from app.models.risk import RiskEvent
from app.models.strategy import StrategyConfig
from app.models.trade_signal import TradeSignal
from app.models.trader import TraderTrade
from app.schemas.paper import PaperFillResponse, PaperOrderResponse, PaperPositionResponse, SignalApprovalResponse
from app.services.control_service import ControlService
from app.services.simulation_service import SimulationService


@dataclass
class RiskCheckResult:
    passed: bool
    message: str
    requested_quantity: float | None = None
    requested_price: float | None = None
    effective_price: float | None = None
    outcome: MarketOutcome | None = None


class PaperExecutionService:
    """Handles deterministic paper-order, fill, and position creation for approved signals."""

    DEFAULT_MAX_ORDER_SIZE = 100.0
    DEFAULT_DAILY_TRADING_LIMIT = 1000.0
    DEFAULT_MAX_SLIPPAGE_BPS = 200

    def __init__(self, db: Session):
        self.db = db
        self.control = ControlService(db)
        self.simulation = SimulationService(db)

    def execute_approved_signal(self, signal: TradeSignal, actor: str, reason: str | None = None) -> SignalApprovalResponse:
        risk = self.validate_signal_for_paper_execution(signal)
        if not risk.passed:
            self._record_approval_event(
                signal=signal,
                decision_type=ApprovalDecisionType.AUTO_SKIPPED,
                actor=actor,
                reason=risk.message,
                metadata_json='{"stage":"risk_gate","execution":"paper"}',
            )
            self._log_risk_event(signal, risk.message)
            self.db.commit()
            return SignalApprovalResponse(
                signal_id=signal.id,
                workflow_status=signal.status,
                approval_recorded=True,
                risk_passed=False,
                message=risk.message,
                paper_order=None,
                paper_fill=None,
                paper_position=None,
            )

        order = PaperOrder(
            signal_id_ref=signal.id,
            trader_id_ref=signal.trader_id,
            market_id_ref=signal.market_id,
            outcome_id_ref=risk.outcome.id if risk.outcome else None,
            side=signal.source_trade.side,
            requested_price=risk.requested_price,
            requested_quantity=risk.requested_quantity,
            effective_price=risk.effective_price,
            status=PaperOrderStatus.APPROVED,
            execution_mode=ExecutionMode.PAPER,
        )
        self.db.add(order)
        self.db.flush()

        order.status = PaperOrderStatus.PLACED
        fill = PaperFill(
            paper_order_id_ref=order.id,
            fill_price=risk.effective_price or risk.requested_price or 0.0,
            fill_quantity=risk.requested_quantity or 0.0,
            fee=round((risk.effective_price or 0.0) * (risk.requested_quantity or 0.0) * 0.002, 6),
            fill_time=(signal.signal_generated_time or signal.generated_at) + timedelta(milliseconds=signal.delay_ms or 0),
        )
        self.db.add(fill)
        self.db.flush()

        order.status = PaperOrderStatus.FILLED
        position = self._upsert_position(
            outcome=risk.outcome,
            side=order.side,
            fill_price=fill.fill_price,
            fill_quantity=fill.fill_quantity,
        )
        signal.status = SignalWorkflowStatus.PAPER_EXECUTED
        self.db.add_all([signal, order, fill, position])
        self.db.commit()
        self.db.refresh(order)
        self.db.refresh(fill)
        self.db.refresh(position)

        return SignalApprovalResponse(
            signal_id=signal.id,
            workflow_status=signal.status,
            approval_recorded=True,
            risk_passed=True,
            message=reason or "Signal approved and paper executed.",
            paper_order=PaperOrderResponse.model_validate(order),
            paper_fill=PaperFillResponse.model_validate(fill),
            paper_position=PaperPositionResponse.model_validate(position),
        )

    def validate_signal_for_paper_execution(self, signal: TradeSignal) -> RiskCheckResult:
        if self.control.get_status().config_value == ControlStatus.EMERGENCY_STOPPED:
            return RiskCheckResult(False, "Paper execution blocked because emergency stop is active.")

        source_trade = signal.source_trade
        if source_trade is None:
            return RiskCheckResult(False, "Paper execution requires a source trade reference.")

        outcome = self._find_outcome_for_trade(source_trade)
        if outcome is None or outcome.price is None:
            return RiskCheckResult(False, "Paper execution failed because market outcome pricing is unavailable.")

        requested_quantity = min(source_trade.quantity, self._get_float_config("paper_max_order_size", self.DEFAULT_MAX_ORDER_SIZE))
        requested_price = source_trade.price or outcome.price
        effective_slippage_pct = self.simulation.estimate_slippage_pct(
            source_trade=source_trade,
            outcome=outcome,
            default_slippage_bps=25,
        )
        effective_slippage_bps = effective_slippage_pct * 10000.0
        max_slippage_bps = self._get_float_config("paper_max_slippage_bps", self.DEFAULT_MAX_SLIPPAGE_BPS)
        if effective_slippage_bps > max_slippage_bps:
            return RiskCheckResult(False, "Paper execution blocked because estimated slippage exceeds threshold.")

        if not self._is_trader_allowed(signal.trader_id):
            return RiskCheckResult(False, "Paper execution blocked because trader is outside whitelist.")

        if not self._is_market_allowed(signal.market_id):
            return RiskCheckResult(False, "Paper execution blocked because market is outside whitelist.")

        daily_notional = self._today_paper_notional()
        requested_notional = requested_quantity * requested_price
        if daily_notional + requested_notional > self._get_float_config(
            "paper_daily_trading_limit",
            self.DEFAULT_DAILY_TRADING_LIMIT,
        ):
            return RiskCheckResult(False, "Paper execution blocked because daily trading limit would be exceeded.")

        effective_price = self.simulation.estimate_effective_entry_price(
            source_price=requested_price,
            current_price=outcome.price,
            side=source_trade.side,
            latency_ms=signal.delay_ms or 0,
            slippage_pct=effective_slippage_pct,
        )
        return RiskCheckResult(
            passed=True,
            message="Paper execution risk checks passed.",
            requested_quantity=requested_quantity,
            requested_price=requested_price,
            effective_price=effective_price,
            outcome=outcome,
        )

    def list_orders(
        self,
        trader_id: int | None = None,
        market_id: int | None = None,
        status: str | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
    ) -> list[PaperOrderResponse]:
        stmt = select(PaperOrder).order_by(PaperOrder.created_at.desc())
        if trader_id is not None:
            stmt = stmt.where(PaperOrder.trader_id_ref == trader_id)
        if market_id is not None:
            stmt = stmt.where(PaperOrder.market_id_ref == market_id)
        if status is not None:
            stmt = stmt.where(PaperOrder.status == status)
        if started_from is not None:
            stmt = stmt.where(PaperOrder.created_at >= started_from)
        if started_to is not None:
            stmt = stmt.where(PaperOrder.created_at <= started_to)
        orders = self.db.scalars(stmt).all()
        return [PaperOrderResponse.model_validate(item) for item in orders]

    def get_order(self, order_id: int) -> PaperOrderResponse | None:
        order = self.db.get(PaperOrder, order_id)
        if order is None:
            return None
        return PaperOrderResponse.model_validate(order)

    def get_order_entity(self, order_id: int) -> PaperOrder | None:
        return self.db.get(PaperOrder, order_id)

    def list_positions(
        self,
        market_id: int | None = None,
        status: str | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
    ) -> list[PaperPositionResponse]:
        stmt = select(PaperPosition).order_by(PaperPosition.updated_at.desc())
        if market_id is not None:
            stmt = stmt.where(PaperPosition.market_id_ref == market_id)
        if status is not None:
            stmt = stmt.where(PaperPosition.status == status)
        if started_from is not None:
            stmt = stmt.where(PaperPosition.updated_at >= started_from)
        if started_to is not None:
            stmt = stmt.where(PaperPosition.updated_at <= started_to)
        positions = self.db.scalars(stmt).all()
        return [PaperPositionResponse.model_validate(item) for item in positions]

    def get_position(self, position_id: int) -> PaperPositionResponse | None:
        position = self.db.get(PaperPosition, position_id)
        if position is None:
            return None
        return PaperPositionResponse.model_validate(position)

    def get_position_summary(self) -> dict[str, float | int]:
        positions = list(self.db.scalars(select(PaperPosition)).all())
        open_positions = [item for item in positions if item.status == PaperPositionStatus.OPEN]
        closed_positions = [item for item in positions if item.status == PaperPositionStatus.CLOSED]
        return {
            "open_positions": len(open_positions),
            "closed_positions": len(closed_positions),
            "total_quantity": round(sum(item.quantity for item in positions), 6),
            "realized_pnl": round(sum(item.realized_pnl for item in positions), 6),
            "unrealized_pnl": round(sum(item.unrealized_pnl for item in positions), 6),
        }

    def list_approval_events(
        self,
        trader_id: int | None = None,
        market_id: int | None = None,
        decision_type: str | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
    ) -> list[ApprovalEvent]:
        stmt = select(ApprovalEvent).join(TradeSignal, ApprovalEvent.signal_id_ref == TradeSignal.id).order_by(
            ApprovalEvent.created_at.desc()
        )
        if trader_id is not None:
            stmt = stmt.where(TradeSignal.trader_id == trader_id)
        if market_id is not None:
            stmt = stmt.where(TradeSignal.market_id == market_id)
        if decision_type is not None:
            stmt = stmt.where(ApprovalEvent.decision_type == decision_type)
        if started_from is not None:
            stmt = stmt.where(ApprovalEvent.created_at >= started_from)
        if started_to is not None:
            stmt = stmt.where(ApprovalEvent.created_at <= started_to)
        return list(self.db.scalars(stmt).all())

    def _upsert_position(
        self,
        outcome: MarketOutcome,
        side: str,
        fill_price: float,
        fill_quantity: float,
    ) -> PaperPosition:
        position = self.db.scalar(
            select(PaperPosition).where(
                PaperPosition.market_id_ref == outcome.market_id,
                PaperPosition.outcome_id_ref == outcome.id,
                PaperPosition.side == side,
                PaperPosition.status == PaperPositionStatus.OPEN,
            )
        )
        now = datetime.now(UTC)
        if position is None:
            position = PaperPosition(
                market_id_ref=outcome.market_id,
                outcome_id_ref=outcome.id,
                side=side,
                quantity=fill_quantity,
                avg_entry_price=fill_price,
                realized_pnl=0.0,
                unrealized_pnl=round(self._mark_to_market_pnl(side, fill_quantity, fill_price, outcome.price or fill_price), 6),
                status=PaperPositionStatus.OPEN,
                opened_at=now,
            )
            self.db.add(position)
            self.db.flush()
            return position

        total_cost = (position.avg_entry_price * position.quantity) + (fill_price * fill_quantity)
        position.quantity += fill_quantity
        position.avg_entry_price = round(total_cost / position.quantity, 6) if position.quantity else 0.0
        position.unrealized_pnl = round(
            self._mark_to_market_pnl(side, position.quantity, position.avg_entry_price, outcome.price or position.avg_entry_price),
            6,
        )
        position.updated_at = now
        self.db.add(position)
        self.db.flush()
        return position

    def _mark_to_market_pnl(self, side: str, quantity: float, entry_price: float, current_price: float) -> float:
        direction = 1 if side.lower() == "buy" else -1
        return (current_price - entry_price) * quantity * direction

    def _find_outcome_for_trade(self, trade: TraderTrade) -> MarketOutcome | None:
        return self.db.scalar(
            select(MarketOutcome).where(
                MarketOutcome.market_id == trade.market_id,
                MarketOutcome.outcome_name == trade.outcome_name,
            )
        )

    def _get_float_config(self, key: str, default: float) -> float:
        config = self.db.scalar(select(StrategyConfig).where(StrategyConfig.config_key == key))
        if config is None:
            return float(default)
        try:
            return float(config.config_value)
        except ValueError:
            return float(default)

    def _get_list_config(self, key: str) -> set[int] | None:
        config = self.db.scalar(select(StrategyConfig).where(StrategyConfig.config_key == key))
        if config is None:
            return None
        value = config.config_value.strip()
        if value in {"", "*"}:
            return None
        return {int(item.strip()) for item in value.split(",") if item.strip()}

    def _is_trader_allowed(self, trader_id: int | None) -> bool:
        if trader_id is None:
            return False
        allowed = self._get_list_config("paper_trader_whitelist")
        return allowed is None or trader_id in allowed

    def _is_market_allowed(self, market_id: int | None) -> bool:
        if market_id is None:
            return False
        allowed = self._get_list_config("paper_market_whitelist")
        return allowed is None or market_id in allowed

    def _today_paper_notional(self) -> float:
        day_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        total = self.db.scalar(
            select(func.coalesce(func.sum(PaperOrder.effective_price * PaperOrder.requested_quantity), 0.0)).where(
                PaperOrder.created_at >= day_start,
                PaperOrder.status.in_([PaperOrderStatus.PLACED, PaperOrderStatus.FILLED]),
            )
        )
        return float(total or 0.0)

    def _log_risk_event(self, signal: TradeSignal, message: str) -> None:
        self.db.add(
            RiskEvent(
                severity=RiskSeverity.WARNING,
                event_type="paper_execution_blocked",
                message=message,
                source="paper_execution_service",
                metadata_json=(
                    f'{{"signal_id": {signal.id}, "trader_id": {signal.trader_id}, "market_id": {signal.market_id}}}'
                ),
            )
        )

    def _record_approval_event(
        self,
        signal: TradeSignal,
        decision_type: str,
        actor: str,
        reason: str | None,
        metadata_json: str | None = None,
    ) -> ApprovalEvent:
        event = ApprovalEvent(
            signal_id_ref=signal.id,
            decision_type=decision_type,
            actor=actor,
            reason=reason,
            metadata_json=metadata_json,
        )
        self.db.add(event)
        self.db.flush()
        return event
