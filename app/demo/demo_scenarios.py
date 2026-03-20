from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.demo.demo_data import SCENARIOS
from app.models.analytics import PerformanceAttribution, PortfolioSnapshot, StrategyDiagnostic
from app.models.execution import ExecutionRequest
from app.models.paper import PaperOrder, PaperPosition
from app.models.readiness import ConfigAuditLog, ConnectorProfile, EnvironmentGuardrail, ReadinessReport
from app.models.safety_review import DeploymentChecklist, OperationalRunbook, SecurityReviewReport, ThreatModelEntry
from app.models.simulation import SimulatedTrade
from app.models.trade_signal import TradeSignal
from app.models.trader import Trader
from app.schemas.demo import DemoOverviewResponse, DemoScenarioResponse, DemoScenarioSummary


class DemoScenarioService:
    """Read-only demo helper that summarizes deterministic seeded flows for reviewers."""

    def __init__(self, db: Session):
        self.db = db

    def list_scenarios(self) -> list[DemoScenarioSummary]:
        return [DemoScenarioSummary(name=item.name, title=item.title, summary=item.summary) for item in SCENARIOS]

    def get_scenario(self, name: str) -> DemoScenarioResponse | None:
        handlers = {
            "signal_to_simulation": self._signal_to_simulation,
            "approval_to_paper_execution": self._approval_to_paper_execution,
            "portfolio_diagnostics": self._portfolio_diagnostics,
            "execution_boundary_and_stub_lifecycle": self._execution_boundary,
            "readiness_and_guardrails": self._readiness_and_guardrails,
            "operational_safety_review": self._operational_safety_review,
        }
        handler = handlers.get(name)
        if handler is None:
            return None
        definition = next(item for item in SCENARIOS if item.name == name)
        return DemoScenarioResponse(
            name=definition.name,
            title=definition.title,
            summary=definition.summary,
            details=handler(),
        )

    def overview(self) -> DemoOverviewResponse:
        return DemoOverviewResponse(
            title="Polymarket Copy Trading Intelligence System Demo Overview",
            summary="Read-only walkthrough of the seeded non-live system across analytics, paper trading, execution boundaries, readiness, and safety review layers.",
            scenarios=self.list_scenarios(),
            counts={
                "signals": self.db.query(TradeSignal).count(),
                "simulated_trades": self.db.query(SimulatedTrade).count(),
                "paper_orders": self.db.query(PaperOrder).count(),
                "execution_requests": self.db.query(ExecutionRequest).count(),
                "connector_profiles": self.db.query(ConnectorProfile).count(),
                "threat_model_entries": self.db.query(ThreatModelEntry).count(),
            },
        )

    def _signal_to_simulation(self) -> dict[str, object]:
        signal = self.db.scalar(
            select(TradeSignal).where(TradeSignal.source_trade_id.is_not(None)).order_by(TradeSignal.generated_at.asc())
        )
        simulation = self.db.scalar(
            select(SimulatedTrade).where(SimulatedTrade.signal_id_ref == signal.id).order_by(SimulatedTrade.created_at.asc())
        )
        trader = self.db.get(Trader, signal.trader_id) if signal is not None and signal.trader_id is not None else None
        return {
            "signal_id": signal.id if signal else None,
            "trader_name": trader.display_name if trader else None,
            "signal_status": signal.status if signal else None,
            "signal_delay_ms": signal.delay_ms if signal else None,
            "simulation_trade_id": simulation.id if simulation else None,
            "simulation_status": simulation.status if simulation else None,
            "simulation_pnl": simulation.pnl if simulation else None,
        }

    def _approval_to_paper_execution(self) -> dict[str, object]:
        order = self.db.scalar(select(PaperOrder).order_by(PaperOrder.created_at.asc()))
        position = self.db.scalar(select(PaperPosition).order_by(PaperPosition.opened_at.asc()))
        return {
            "paper_order_id": order.id if order else None,
            "paper_order_status": order.status if order else None,
            "paper_fill_count": len(order.fills) if order else 0,
            "paper_position_id": position.id if position else None,
            "paper_position_status": position.status if position else None,
            "paper_position_unrealized_pnl": position.unrealized_pnl if position else None,
        }

    def _portfolio_diagnostics(self) -> dict[str, object]:
        snapshot = self.db.scalar(select(PortfolioSnapshot).order_by(PortfolioSnapshot.snapshot_time.desc()))
        diagnostic = self.db.scalar(select(StrategyDiagnostic).order_by(StrategyDiagnostic.diagnostic_time.desc()))
        attribution = self.db.scalar(select(PerformanceAttribution).order_by(PerformanceAttribution.attribution_time.desc()))
        return {
            "latest_snapshot_id": snapshot.id if snapshot else None,
            "open_position_count": snapshot.open_position_count if snapshot else None,
            "max_drawdown": snapshot.max_drawdown if snapshot else None,
            "latest_diagnostic_metric": diagnostic.metric_name if diagnostic else None,
            "latest_attribution_type": attribution.attribution_type if attribution else None,
        }

    def _execution_boundary(self) -> dict[str, object]:
        request = self.db.scalar(
            select(ExecutionRequest)
            .where(ExecutionRequest.execution_mode == "connector_stub")
            .order_by(ExecutionRequest.created_at.desc())
        )
        latest_order = request.venue_orders[-1] if request and request.venue_orders else None
        latest_event = latest_order.events[-1] if latest_order and latest_order.events else None
        return {
            "execution_request_id": request.id if request else None,
            "execution_status": request.status if request else None,
            "venue_order_id": latest_order.id if latest_order else None,
            "venue_order_status": latest_order.status if latest_order else None,
            "latest_event_type": latest_event.event_type if latest_event else None,
        }

    def _readiness_and_guardrails(self) -> dict[str, object]:
        connector = self.db.scalar(select(ConnectorProfile).where(ConnectorProfile.is_default.is_(True)))
        guardrail = self.db.scalar(select(EnvironmentGuardrail).order_by(EnvironmentGuardrail.created_at.desc()))
        report = self.db.scalar(select(ReadinessReport).order_by(ReadinessReport.generated_at.desc()))
        return {
            "connector_profile_name": connector.name if connector else None,
            "connector_mode": connector.mode if connector else None,
            "guardrail_environment": guardrail.environment_name if guardrail else None,
            "allow_stub_execution": guardrail.allow_stub_execution if guardrail else None,
            "readiness_report_status": report.status if report else None,
            "config_audit_log_count": self.db.query(ConfigAuditLog).count(),
        }

    def _operational_safety_review(self) -> dict[str, object]:
        threat = self.db.scalar(select(ThreatModelEntry).order_by(ThreatModelEntry.updated_at.desc()))
        checklist = self.db.scalar(select(DeploymentChecklist).order_by(DeploymentChecklist.generated_at.desc()))
        runbook = self.db.scalar(select(OperationalRunbook).where(OperationalRunbook.is_active.is_(True)).order_by(OperationalRunbook.updated_at.desc()))
        review = self.db.scalar(select(SecurityReviewReport).order_by(SecurityReviewReport.generated_at.desc()))
        return {
            "latest_threat_title": threat.title if threat else None,
            "latest_threat_impact": threat.impact_level if threat else None,
            "latest_checklist_status": checklist.status if checklist else None,
            "latest_runbook_name": runbook.name if runbook else None,
            "latest_security_review_status": review.overall_status if review else None,
        }
