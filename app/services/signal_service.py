from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import ApprovalDecisionType, DecisionType, SignalDirection, SignalWorkflowStatus
from app.schemas.execution import (
    ExecutionAuditLogResponse,
    ExecutionRequestResponse,
    VenueOrderEventResponse,
    VenueOrderResponse,
)
from app.models.paper import ApprovalEvent
from app.models.simulation import SignalDecision
from app.models.trade_signal import TradeSignal
from app.models.trader import Trader
from app.schemas.paper import (
    ApprovalEventResponse,
    PaperFillResponse,
    PaperOrderResponse,
    PaperPositionResponse,
    SignalApprovalRequest,
    SignalApprovalResponse,
)
from app.schemas.signal import SignalDetailResponse, SignalResponse
from app.schemas.simulation import SimulatedTradeResponse
from app.services.paper_execution_service import PaperExecutionService
from app.services.portfolio_analytics_service import PortfolioAnalyticsService


class SignalService:
    """Handles signal generation and read APIs for enriched signal data."""

    def __init__(self, db: Session):
        self.db = db

    def generate_for_trader(self, trader: Trader) -> TradeSignal:
        direction = SignalDirection.WATCH
        if trader.score >= 70:
            direction = SignalDirection.FOLLOW
        elif trader.score < 30:
            direction = SignalDirection.IGNORE

        signal = TradeSignal(
            trader_id=trader.id,
            market_id=None,
            direction=direction,
            confidence=min(max(trader.score / 100.0, 0.05), 0.99),
            rationale=(
                "Rule-based monitoring signal derived from trader score. "
                "Execution intentionally disabled in Phase 1."
            ),
            status=SignalWorkflowStatus.PENDING,
            execution_ready=False,
        )
        self.db.add(signal)
        self.db.commit()
        self.db.refresh(signal)
        return signal

    def list_signals(self) -> list[TradeSignal]:
        return list(self.db.scalars(select(TradeSignal).order_by(TradeSignal.generated_at.desc())).all())

    def list_signal_responses(self) -> list[SignalResponse]:
        return [SignalResponse.model_validate(item) for item in self.list_signals()]

    def get_signal_detail(self, signal_id: int) -> SignalDetailResponse | None:
        signal = self.db.get(TradeSignal, signal_id)
        if signal is None:
            return None
        related = [SimulatedTradeResponse.model_validate(item) for item in signal.simulations]
        base = SignalResponse.model_validate(signal)
        paper_orders = [PaperOrderResponse.model_validate(item) for item in signal.paper_orders]
        direct_positions = self._direct_positions(signal)
        context_positions = self._market_context_positions(signal)
        approvals = [ApprovalEventResponse.model_validate(item) for item in signal.approval_events]
        fill_responses = [PaperFillResponse.model_validate(fill) for order in signal.paper_orders for fill in order.fills]
        analytics = PortfolioAnalyticsService(self.db)
        execution_requests = [ExecutionRequestResponse.model_validate(item) for item in signal.execution_requests]
        venue_orders = [
            VenueOrderResponse.model_validate(order)
            for request in signal.execution_requests
            for order in sorted(request.venue_orders, key=lambda item: item.created_at)
        ]
        recent_venue_events = [
            VenueOrderEventResponse.model_validate(event)
            for request in signal.execution_requests
            for order in request.venue_orders
            for event in sorted(order.events, key=lambda item: item.created_at, reverse=True)[:2]
        ]
        recent_venue_events = sorted(recent_venue_events, key=lambda item: item.created_at, reverse=True)[:5]
        venue_order_status_counts = self._venue_status_counts(venue_orders)
        latest_venue_order_status = venue_orders[-1].status if venue_orders else None
        recent_audit_logs = [
            ExecutionAuditLogResponse.model_validate(log)
            for request in signal.execution_requests
            for log in sorted(request.audit_logs, key=lambda item: item.created_at, reverse=True)[:2]
        ][:5]
        return SignalDetailResponse(
            **base.model_dump(),
            workflow_status=signal.status,
            paper_performance_summary=analytics.get_signal_performance_summary(signal.id),
            recent_diagnostics=analytics.recent_signal_diagnostics(signal.id),
            approval_history=approvals,
            related_simulations=related,
            related_paper_orders=paper_orders,
            related_paper_fills=fill_responses,
            direct_paper_positions=direct_positions,
            related_market_positions=context_positions,
            related_execution_requests=execution_requests,
            recent_execution_audit_logs=recent_audit_logs,
            related_venue_orders=venue_orders,
            recent_venue_order_events=recent_venue_events,
            venue_order_status_counts=venue_order_status_counts,
            latest_venue_order_status=latest_venue_order_status,
        )

    def approve_signal(self, signal_id: int, payload: SignalApprovalRequest) -> SignalApprovalResponse | None:
        signal = self.db.get(TradeSignal, signal_id)
        if signal is None:
            return None
        if signal.status == SignalWorkflowStatus.PAPER_EXECUTED:
            return SignalApprovalResponse(
                signal_id=signal.id,
                workflow_status=signal.status,
                approval_recorded=False,
                risk_passed=True,
                message="Signal has already been paper executed.",
                paper_order=None,
                paper_fill=None,
                paper_position=None,
            )
        if signal.status == SignalWorkflowStatus.REJECTED:
            return SignalApprovalResponse(
                signal_id=signal.id,
                workflow_status=signal.status,
                approval_recorded=False,
                risk_passed=False,
                message="Rejected signals cannot be approved without a reset.",
                paper_order=None,
                paper_fill=None,
                paper_position=None,
            )

        signal.status = SignalWorkflowStatus.APPROVED
        self.db.add(signal)
        self.db.add(
            SignalDecision(
                signal_id_ref=signal.id,
                decision_type=DecisionType.MANUAL_APPROVED,
                decided_by=payload.actor,
                reason=payload.reason,
                metadata_json='{"phase":"2","execution":"paper"}',
                decided_at=datetime.now(UTC),
            )
        )
        self.db.add(
            ApprovalEvent(
                signal_id_ref=signal.id,
                decision_type=ApprovalDecisionType.APPROVED,
                actor=payload.actor,
                reason=payload.reason,
                metadata_json='{"phase":"2","workflow":"approval"}',
            )
        )
        self.db.flush()
        return PaperExecutionService(self.db).execute_approved_signal(signal, payload.actor, payload.reason)

    def reject_signal(self, signal_id: int, payload: SignalApprovalRequest) -> SignalApprovalResponse | None:
        signal = self.db.get(TradeSignal, signal_id)
        if signal is None:
            return None
        signal.status = SignalWorkflowStatus.REJECTED
        self.db.add(signal)
        self.db.add(
            SignalDecision(
                signal_id_ref=signal.id,
                decision_type=DecisionType.MANUAL_REJECTED,
                decided_by=payload.actor,
                reason=payload.reason,
                metadata_json='{"phase":"2","execution":"paper"}',
                decided_at=datetime.now(UTC),
            )
        )
        self.db.add(
            ApprovalEvent(
                signal_id_ref=signal.id,
                decision_type=ApprovalDecisionType.REJECTED,
                actor=payload.actor,
                reason=payload.reason,
                metadata_json='{"phase":"2","workflow":"rejection"}',
            )
        )
        self.db.commit()
        return SignalApprovalResponse(
            signal_id=signal.id,
            workflow_status=signal.status,
            approval_recorded=True,
            risk_passed=False,
            message=payload.reason or "Signal rejected.",
            paper_order=None,
            paper_fill=None,
            paper_position=None,
        )

    def _direct_positions(self, signal: TradeSignal):
        if not signal.paper_orders:
            return []
        from app.models.paper import PaperPosition

        seen: set[int] = set()
        positions: list[PaperPosition] = []
        for order in signal.paper_orders:
            matched = list(
                self.db.scalars(
                    select(PaperPosition).where(
                        PaperPosition.market_id_ref == order.market_id_ref,
                        PaperPosition.outcome_id_ref == order.outcome_id_ref,
                        PaperPosition.side == order.side,
                    )
                ).all()
            )
            for item in matched:
                if item.id not in seen:
                    seen.add(item.id)
                    positions.append(item)
        return [PaperPositionResponse.model_validate(item) for item in positions]

    def _market_context_positions(self, signal: TradeSignal):
        if signal.source_trade is None:
            return []
        from app.models.paper import PaperPosition

        direct_ids = {item.id for item in self._direct_position_entities(signal)}
        positions = list(
            self.db.scalars(
                select(PaperPosition).where(
                    PaperPosition.market_id_ref == signal.market_id,
                    PaperPosition.side == signal.source_trade.side,
                )
            ).all()
        )
        context_only = [item for item in positions if item.id not in direct_ids]
        return [PaperPositionResponse.model_validate(item) for item in context_only]

    def _direct_position_entities(self, signal: TradeSignal):
        if not signal.paper_orders:
            return []
        from app.models.paper import PaperPosition

        seen: set[int] = set()
        positions: list[PaperPosition] = []
        for order in signal.paper_orders:
            matched = list(
                self.db.scalars(
                    select(PaperPosition).where(
                        PaperPosition.market_id_ref == order.market_id_ref,
                        PaperPosition.outcome_id_ref == order.outcome_id_ref,
                        PaperPosition.side == order.side,
                    )
                ).all()
            )
            for item in matched:
                if item.id not in seen:
                    seen.add(item.id)
                    positions.append(item)
        return positions

    def _venue_status_counts(self, venue_orders: list[VenueOrderResponse]) -> dict[str, int]:
        counts = {
            "accepted": 0,
            "working": 0,
            "filled": 0,
            "cancelled": 0,
            "rejected": 0,
            "expired": 0,
        }
        for order in venue_orders:
            if order.status in counts:
                counts[order.status] += 1
        return counts
