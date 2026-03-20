from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import BoundaryExecutionMode, ControlStatus, ExecutionRequestStatus, PaperOrderStatus
from app.models.execution import ExecutionRequest, SignerProfile
from app.models.market import MarketOutcome
from app.models.paper import PaperOrder
from app.models.strategy import StrategyConfig
from app.models.trade_signal import TradeSignal
from app.services.control_service import ControlService
from app.services.execution.readiness_service import ReadinessService
from app.services.execution.signer_interface import MockSignerBoundary
from app.services.simulation_service import SimulationService


@dataclass
class PreflightValidationResult:
    valid: bool
    summary: dict[str, object]
    failure_reason: str | None = None


class ExecutionPreflightService:
    """Runs deterministic preflight validation before any execution-boundary action."""

    DEFAULT_MAX_ORDER_SIZE = 100.0
    DEFAULT_DAILY_TRADING_LIMIT = 1000.0
    DEFAULT_MAX_SLIPPAGE_BPS = 200.0

    def __init__(self, db: Session):
        self.db = db
        self.control = ControlService(db)
        self.readiness = ReadinessService(db)
        self.signer_boundary = MockSignerBoundary()
        self.simulation = SimulationService(db)

    def validate_request(self, request: ExecutionRequest) -> PreflightValidationResult:
        summary: dict[str, object] = {
            "checks": [],
            "signer_mode": None,
            "execution_mode": request.execution_mode,
            "environment_name": self.readiness.active_guardrail().environment_name,
        }

        if self.control.get_status().config_value == ControlStatus.EMERGENCY_STOPPED:
            return self._reject(summary, "Emergency stop is active.")
        summary["checks"].append("control_status")

        if request.execution_mode not in self._allowed_execution_modes():
            return self._reject(summary, "Execution mode is not allowed in this environment.")
        summary["checks"].append("execution_mode")

        guardrail = self.readiness.active_guardrail()
        if request.execution_mode == BoundaryExecutionMode.CONNECTOR_STUB and not guardrail.allow_stub_execution:
            return self._reject(summary, "Active environment guardrail blocks stub execution.")
        summary["checks"].append("environment_guardrails")

        signal = request.signal or (self.db.get(TradeSignal, request.signal_id_ref) if request.signal_id_ref else None)
        if signal is not None and signal.status not in {"approved", "paper_executed"}:
            return self._reject(summary, "Signal status is not valid for execution requests.")
        summary["checks"].append("signal_status")

        paper_order = request.paper_order or (
            self.db.get(PaperOrder, request.paper_order_id_ref) if request.paper_order_id_ref else None
        )
        if paper_order is not None and paper_order.status not in {PaperOrderStatus.APPROVED, PaperOrderStatus.FILLED, PaperOrderStatus.PLACED}:
            return self._reject(summary, "Paper order status is not valid for execution requests.")
        summary["checks"].append("paper_order_status")

        if not self._is_allowed("paper_trader_whitelist", request.trader_id_ref):
            return self._reject(summary, "Trader is outside whitelist.")
        summary["checks"].append("trader_whitelist")

        if not self._is_allowed("paper_market_whitelist", request.market_id_ref):
            return self._reject(summary, "Market is outside whitelist.")
        summary["checks"].append("market_whitelist")

        max_order_size = self._get_float_config("paper_max_order_size", self.DEFAULT_MAX_ORDER_SIZE)
        if request.requested_quantity and request.requested_quantity > max_order_size:
            return self._reject(summary, "Requested quantity exceeds max order size.")
        summary["checks"].append("max_order_size")

        daily_limit = self._get_float_config("paper_daily_trading_limit", self.DEFAULT_DAILY_TRADING_LIMIT)
        daily_total = self._today_execution_notional()
        request_notional = (request.requested_price or 0.0) * (request.requested_quantity or 0.0)
        if daily_total + request_notional > daily_limit:
            return self._reject(summary, "Daily trading limit would be exceeded.")
        summary["checks"].append("daily_trading_limit")

        outcome = request.outcome or (
            self.db.get(MarketOutcome, request.outcome_id_ref) if request.outcome_id_ref else None
        )
        if outcome is None or outcome.price is None:
            return self._reject(summary, "Outcome pricing is unavailable for execution preflight.")
        summary["checks"].append("pricing_availability")

        source_price = request.requested_price or outcome.price
        if request.requested_quantity and request.side:
            estimated_slippage_pct = self.simulation.estimate_effective_entry_price(
                source_price=source_price,
                current_price=outcome.price,
                side=request.side,
                latency_ms=0,
                slippage_pct=0.0,
            )
            max_slippage_bps = self._get_float_config("paper_max_slippage_bps", self.DEFAULT_MAX_SLIPPAGE_BPS)
            implied_slippage_bps = abs((estimated_slippage_pct - source_price) / max(source_price, 0.0001)) * 10000.0
            if implied_slippage_bps > max_slippage_bps:
                return self._reject(summary, "Implied slippage exceeds threshold.")
        summary["checks"].append("slippage_threshold")

        signer_profile = self._active_signer_profile()
        summary["signer_mode"] = signer_profile.mode if signer_profile else None
        signer_valid, signer_message = self.signer_boundary.validate_profile(signer_profile)
        if not signer_valid:
            return self._reject(summary, signer_message)
        summary["checks"].append("signer_profile")

        return PreflightValidationResult(valid=True, summary=summary)

    def _reject(self, summary: dict[str, object], reason: str) -> PreflightValidationResult:
        summary["rejected"] = True
        summary["reason"] = reason
        return PreflightValidationResult(valid=False, summary=summary, failure_reason=reason)

    def _active_signer_profile(self) -> SignerProfile | None:
        return self.db.scalar(select(SignerProfile).where(SignerProfile.is_active.is_(True)))

    def _get_float_config(self, key: str, default: float) -> float:
        config = self.db.scalar(select(StrategyConfig).where(StrategyConfig.config_key == key))
        if config is None:
            return default
        try:
            return float(config.config_value)
        except ValueError:
            return default

    def _is_allowed(self, key: str, reference_id: int | None) -> bool:
        if reference_id is None:
            return False
        config = self.db.scalar(select(StrategyConfig).where(StrategyConfig.config_key == key))
        if config is None or config.config_value.strip() in {"", "*"}:
            return True
        allowed = {int(item.strip()) for item in config.config_value.split(",") if item.strip()}
        return reference_id in allowed

    def _today_execution_notional(self) -> float:
        from datetime import UTC, datetime

        day_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        total = self.db.scalar(
            select(func.coalesce(func.sum(ExecutionRequest.requested_price * ExecutionRequest.requested_quantity), 0.0))
            .where(
                ExecutionRequest.created_at >= day_start,
                ExecutionRequest.status.in_([ExecutionRequestStatus.VALIDATED, ExecutionRequestStatus.DRY_RUN_COMPLETED, ExecutionRequestStatus.STUB_SUBMITTED]),
            )
        )
        return float(total or 0.0)

    def _allowed_execution_modes(self) -> set[str]:
        config = self.db.scalar(select(StrategyConfig).where(StrategyConfig.config_key == "execution_allowed_modes"))
        if config is None or config.config_value.strip() == "":
            return {BoundaryExecutionMode.DRY_RUN, BoundaryExecutionMode.CONNECTOR_STUB}
        return {item.strip() for item in config.config_value.split(",") if item.strip()}
