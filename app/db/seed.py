from datetime import UTC, datetime, timedelta

from app.core.enums import (
    ApprovalDecisionType,
    AuditEventLevel,
    BoundaryExecutionMode,
    ChecklistStatus,
    ConnectorProfileMode,
    DeploymentChecklistType,
    DecisionType,
    ExecutionRequestStatus,
    ExecutionRequestedAction,
    ExecutionMode,
    NotificationChannel,
    NotificationStatus,
    PaperOrderStatus,
    PaperPositionStatus,
    RiskSeverity,
    RunbookType,
    ReadinessStatus,
    SignalDirection,
    SignerProfileMode,
    SignalWorkflowStatus,
    SimulationMode,
    SimulationRunStatus,
    SimulationTradeStatus,
    EvaluationReportStatus,
    EvaluationReportType,
    LegacyExitMode,
    PositionExitEventType,
    PositionLifecycleStateType,
    VenueName,
    VenueOrderActionType,
    VenueOrderStatus,
    ThreatCategory,
    ImpactLevel,
    LikelihoodLevel,
    MitigationStatus,
)
from app.db import imports  # noqa: F401
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models.evaluation import ConfigComparisonRun, EvaluationMetric, EvaluationReport
from app.models.market import Market, MarketOutcome
from app.models.notification import Notification
from app.models.execution import ExecutionAuditLog, ExecutionRequest, SignerProfile
from app.models.paper import ApprovalEvent, PaperFill, PaperOrder, PaperPosition
from app.models.position_lifecycle import ExitPolicyConfig, PositionExitEvent, PositionLifecycleState
from app.models.readiness import ConfigAuditLog, ConnectorProfile, EnvironmentGuardrail, ReadinessReport
from app.models.risk import RiskEvent
from app.models.shadow import (
    CopyTradeConfig,
    ExternalSyncState,
    MarketOverride,
    PortfolioConfig,
    RiskConfig as ShadowRiskConfig,
    TraderOverride,
    VirtualAccount,
    VirtualAccountSnapshot,
    VirtualLedgerEntry,
)
from app.models.safety_review import DeploymentChecklist, OperationalRunbook, SecurityReviewReport, ThreatModelEntry
from app.models.simulation import SignalDecision, SimulatedTrade, SimulationRun
from app.models.strategy import StrategyConfig
from app.models.system import SystemHealthLog
from app.models.trade_signal import TradeSignal
from app.models.trader_selection import TraderRotationEvent, TraderSelectionProfile, TraderSelectionState
from app.models.trader import Trader, TraderSnapshot, TraderTrade
from app.models.venue import VenueOrder, VenueOrderEvent
from app.services.control_service import CONTROL_STATUS_KEY
from app.services.portfolio_analytics_service import PortfolioAnalyticsService


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(Trader).count() > 0:
            return

        now = datetime.now(UTC)
        source_trade_time_alpha = now - timedelta(hours=3, minutes=10)
        signal_time_alpha = source_trade_time_alpha + timedelta(milliseconds=650)
        source_trade_time_beta = now - timedelta(hours=6, minutes=20)
        signal_time_beta = source_trade_time_beta + timedelta(milliseconds=1200)

        market = Market(
            polymarket_market_id="pmkt-001",
            slug="us-election-2028-winner",
            question="Who will win the 2028 US presidential election?",
            category="politics",
            status="active",
            end_time=now + timedelta(days=120),
        )
        db.add(market)
        db.flush()

        db.add_all(
            [
                MarketOutcome(market_id=market.id, outcome_name="Candidate A", price=0.44, probability=0.44),
                MarketOutcome(market_id=market.id, outcome_name="Candidate B", price=0.38, probability=0.38),
            ]
        )

        traders = [
            Trader(
                wallet_address="0xalpha",
                display_name="Alpha Research",
                score=78.5,
                total_volume=18500,
                win_rate=0.67,
                last_trade_at=now - timedelta(hours=2),
            ),
            Trader(
                wallet_address="0xbeta",
                display_name="Beta Macro",
                score=51.2,
                total_volume=9100,
                win_rate=0.58,
                last_trade_at=now - timedelta(days=1),
            ),
        ]
        db.add_all(traders)
        db.flush()

        db.add_all(
            [
                TraderSnapshot(
                    trader_id=traders[0].id,
                    realized_pnl=12.3,
                    unrealized_pnl=3.4,
                    win_rate=0.67,
                    average_position_size=925.0,
                    open_positions=2,
                    score=78.5,
                    roi_7d=0.081,
                    roi_30d=0.154,
                    win_rate_7d=0.71,
                    win_rate_30d=0.67,
                    recent_trade_count=14,
                    score_decay_factor=0.965,
                    last_trade_at=now - timedelta(hours=2),
                ),
                TraderSnapshot(
                    trader_id=traders[1].id,
                    realized_pnl=5.2,
                    unrealized_pnl=1.1,
                    win_rate=0.58,
                    average_position_size=540.0,
                    open_positions=1,
                    score=51.2,
                    roi_7d=0.021,
                    roi_30d=0.064,
                    win_rate_7d=0.5,
                    win_rate_30d=0.58,
                    recent_trade_count=9,
                    score_decay_factor=0.922,
                    last_trade_at=now - timedelta(days=1),
                ),
            ]
        )

        db.add_all(
            [
                TraderTrade(
                    trader_id=traders[0].id,
                    market_id=market.id,
                    side="buy",
                    outcome_name="Candidate A",
                    quantity=100.0,
                    price=0.41,
                    notional_value=41.0,
                    fee_amount=0.2,
                    realized_pnl=2.1,
                    external_trade_id="trade-001",
                    executed_at=source_trade_time_alpha,
                    raw_payload='{"source":"seed"}',
                ),
                TraderTrade(
                    trader_id=traders[1].id,
                    market_id=market.id,
                    side="sell",
                    outcome_name="Candidate B",
                    quantity=50.0,
                    price=0.39,
                    notional_value=19.5,
                    fee_amount=0.1,
                    realized_pnl=-0.6,
                    external_trade_id="trade-002",
                    executed_at=source_trade_time_beta,
                    raw_payload='{"source":"seed"}',
                ),
            ]
        )
        db.flush()

        alpha_trade = traders[0].trades[0]
        beta_trade = traders[1].trades[0]

        signals = [
            TradeSignal(
                trader_id=traders[0].id,
                market_id=market.id,
                source_trade_id=alpha_trade.id,
                direction=SignalDirection.FOLLOW,
                confidence=0.82,
                rationale="Seeded paper-executed signal for top trader.",
                status=SignalWorkflowStatus.PAPER_EXECUTED,
                execution_ready=False,
                source_trade_time=source_trade_time_alpha,
                signal_generated_time=signal_time_alpha,
                delay_ms=650,
                generated_at=signal_time_alpha,
            ),
            TradeSignal(
                trader_id=traders[1].id,
                market_id=market.id,
                source_trade_id=beta_trade.id,
                direction=SignalDirection.WATCH,
                confidence=0.56,
                rationale="Seeded rejected signal for mid-tier trader.",
                status=SignalWorkflowStatus.REJECTED,
                execution_ready=False,
                source_trade_time=source_trade_time_beta,
                signal_generated_time=signal_time_beta,
                delay_ms=1200,
                generated_at=signal_time_beta,
            ),
            TradeSignal(
                trader_id=traders[0].id,
                market_id=market.id,
                source_trade_id=alpha_trade.id,
                direction=SignalDirection.FOLLOW,
                confidence=0.74,
                rationale="Seeded approved-only signal pending paper review.",
                status=SignalWorkflowStatus.APPROVED,
                execution_ready=False,
                source_trade_time=source_trade_time_alpha + timedelta(minutes=5),
                signal_generated_time=signal_time_alpha + timedelta(minutes=5, milliseconds=400),
                delay_ms=400,
                generated_at=signal_time_alpha + timedelta(minutes=5, milliseconds=400),
            ),
        ]
        db.add_all(signals)
        db.flush()

        simulation_run = SimulationRun(
            name="Seeded Fixed Latency Evaluation",
            description="Baseline Phase 1.5 seeded simulation run.",
            mode=SimulationMode.FIXED_LATENCY,
            fixed_latency_ms=900,
            default_slippage_bps=35,
            enabled=True,
            config_json='{"seed":true,"approximation":"current outcome mark"}',
            started_at=now - timedelta(minutes=20),
            finished_at=now - timedelta(minutes=19),
            status=SimulationRunStatus.COMPLETED,
        )
        db.add(simulation_run)
        db.flush()

        outcomes = {item.outcome_name: item for item in market.outcomes}
        db.add_all(
            [
                SimulatedTrade(
                    simulation_run_id=simulation_run.id,
                    signal_id_ref=signals[0].id,
                    trader_id_ref=traders[0].id,
                    market_id_ref=market.id,
                    outcome_id_ref=outcomes["Candidate A"].id,
                    source_trade_id_ref=alpha_trade.id,
                    source_trade_time=source_trade_time_alpha,
                    signal_generated_time=signal_time_alpha,
                    simulated_entry_time=signal_time_alpha + timedelta(milliseconds=900),
                    latency_ms=900,
                    entry_price=0.4155,
                    source_price=0.41,
                    estimated_slippage_pct=0.0134,
                    quantity=100.0,
                    side="buy",
                    exit_price=0.44,
                    pnl=2.45,
                    pnl_pct=0.058965,
                    status=SimulationTradeStatus.EXITED,
                    simulation_mode=SimulationMode.FIXED_LATENCY,
                    notes="Seeded deterministic outcome mark simulation.",
                ),
                SimulatedTrade(
                    simulation_run_id=simulation_run.id,
                    signal_id_ref=signals[1].id,
                    trader_id_ref=traders[1].id,
                    market_id_ref=market.id,
                    outcome_id_ref=outcomes["Candidate B"].id,
                    source_trade_id_ref=beta_trade.id,
                    source_trade_time=source_trade_time_beta,
                    signal_generated_time=signal_time_beta,
                    simulated_entry_time=signal_time_beta + timedelta(milliseconds=900),
                    latency_ms=900,
                    entry_price=0.3832,
                    source_price=0.39,
                    estimated_slippage_pct=0.0175,
                    quantity=50.0,
                    side="sell",
                    exit_price=0.38,
                    pnl=0.16,
                    pnl_pct=0.008351,
                    status=SimulationTradeStatus.EXITED,
                    simulation_mode=SimulationMode.FIXED_LATENCY,
                    notes="Seeded deterministic outcome mark simulation.",
                ),
            ]
        )
        db.add_all(
            [
                SignalDecision(
                    signal_id_ref=signals[0].id,
                    decision_type=DecisionType.AUTO,
                    decided_by="seed",
                    reason="Seeded automatic simulation evaluation before paper execution.",
                    metadata_json='{"seed":true,"execution":"disabled"}',
                    decided_at=signal_time_alpha + timedelta(seconds=1),
                ),
                SignalDecision(
                    signal_id_ref=signals[1].id,
                    decision_type=DecisionType.MANUAL_REJECTED,
                    decided_by="ops@example.local",
                    reason="Rejected during seeded approval review.",
                    metadata_json='{"seed":true,"review":"manual"}',
                    decided_at=signal_time_beta + timedelta(seconds=2),
                ),
                SignalDecision(
                    signal_id_ref=signals[2].id,
                    decision_type=DecisionType.MANUAL_APPROVED,
                    decided_by="ops@example.local",
                    reason="Approved for seeded paper-trading review.",
                    metadata_json='{"seed":true,"review":"manual"}',
                    decided_at=signal_time_alpha + timedelta(minutes=5, seconds=2),
                ),
            ]
        )
        paper_order = PaperOrder(
            signal_id_ref=signals[0].id,
            trader_id_ref=traders[0].id,
            market_id_ref=market.id,
            outcome_id_ref=outcomes["Candidate A"].id,
            side="buy",
            requested_price=0.41,
            requested_quantity=100.0,
            effective_price=0.4178,
            status=PaperOrderStatus.FILLED,
            execution_mode=ExecutionMode.PAPER,
            created_at=signal_time_alpha + timedelta(seconds=3),
        )
        db.add(paper_order)
        db.flush()
        db.add(
            PaperFill(
                paper_order_id_ref=paper_order.id,
                fill_price=0.4178,
                fill_quantity=100.0,
                fee=0.08356,
                fill_time=signal_time_alpha + timedelta(seconds=4),
            )
        )
        active_follow_position = PaperPosition(
            market_id_ref=market.id,
            outcome_id_ref=outcomes["Candidate A"].id,
            side="buy",
            quantity=100.0,
            avg_entry_price=0.4178,
            realized_pnl=0.0,
            unrealized_pnl=2.22,
            status=PaperPositionStatus.OPEN,
            opened_at=signal_time_alpha + timedelta(seconds=4),
        )
        db.add(active_follow_position)
        legacy_position = PaperPosition(
            market_id_ref=market.id,
            outcome_id_ref=outcomes["Candidate B"].id,
            side="sell",
            quantity=40.0,
            avg_entry_price=0.39,
            realized_pnl=0.0,
            unrealized_pnl=-0.4,
            status=PaperPositionStatus.OPEN,
            opened_at=signal_time_beta + timedelta(minutes=1),
        )
        db.add(legacy_position)
        db.flush()
        db.add_all(
            [
                ApprovalEvent(
                    signal_id_ref=signals[0].id,
                    decision_type=ApprovalDecisionType.APPROVED,
                    actor="ops@example.local",
                    reason="Approved for seeded paper execution.",
                    metadata_json='{"seed":true,"paper_execution":"filled"}',
                    created_at=signal_time_alpha + timedelta(seconds=2),
                ),
                ApprovalEvent(
                    signal_id_ref=signals[1].id,
                    decision_type=ApprovalDecisionType.REJECTED,
                    actor="ops@example.local",
                    reason="Rejected by seeded operator review.",
                    metadata_json='{"seed":true,"paper_execution":"none"}',
                    created_at=signal_time_beta + timedelta(seconds=3),
                ),
                ApprovalEvent(
                    signal_id_ref=signals[2].id,
                    decision_type=ApprovalDecisionType.APPROVED,
                    actor="ops@example.local",
                    reason="Approved but not yet executed in seed data.",
                    metadata_json='{"seed":true,"paper_execution":"pending"}',
                    created_at=signal_time_alpha + timedelta(minutes=5, seconds=3),
                ),
            ]
        )

        db.add_all(
            [
                StrategyConfig(
                    config_key=CONTROL_STATUS_KEY,
                    config_value="running",
                    description="Global control state for analytics and monitoring services.",
                ),
                StrategyConfig(
                    config_key="paper_max_order_size",
                    config_value="100",
                    description="Maximum paper order quantity per approved signal.",
                ),
                StrategyConfig(
                    config_key="paper_daily_trading_limit",
                    config_value="1000",
                    description="Daily paper notional limit.",
                ),
                StrategyConfig(
                    config_key="paper_trader_whitelist",
                    config_value="*",
                    description="Comma-separated trader ids or * for all.",
                ),
                StrategyConfig(
                    config_key="paper_market_whitelist",
                    config_value="*",
                    description="Comma-separated market ids or * for all.",
                ),
                StrategyConfig(
                    config_key="paper_max_slippage_bps",
                    config_value="200",
                    description="Maximum allowed slippage for deterministic paper execution.",
                ),
                StrategyConfig(
                    config_key="execution_allowed_modes",
                    config_value="dry_run,connector_stub",
                    description="Allowed non-live execution modes for the execution boundary.",
                ),
            ]
        )
        db.add_all(
            [
                SignerProfile(
                    name="default-mock-signer",
                    mode=SignerProfileMode.MOCK,
                    is_active=True,
                    description="Default active signer boundary profile for dry-run validation.",
                ),
                SignerProfile(
                    name="disabled-signer",
                    mode=SignerProfileMode.DISABLED,
                    is_active=False,
                    description="Disabled signer profile retained for rejection-path tests.",
                ),
            ]
        )
        db.flush()
        active_signer = db.query(SignerProfile).filter(SignerProfile.name == "default-mock-signer").one()
        db.add(
            RiskEvent(
                severity=RiskSeverity.WARNING,
                event_type="drawdown_watch",
                message="Observed mild drawdown concentration in monitored trader cohort.",
                source="seed",
                metadata_json='{"threshold":"soft"}',
            )
        )
        db.add(
            SystemHealthLog(
                component="seed",
                status="ok",
                message="Seed data loaded.",
                details_json='{"records":"baseline"}',
            )
        )
        db.add(
            Notification(
                channel=NotificationChannel.TELEGRAM,
                recipient="@ops-room",
                subject="Seed Notification",
                body="Monitoring stack seeded successfully.",
                status=NotificationStatus.SENT,
                sent_at=now,
            )
        )
        dry_run_request = ExecutionRequest(
            signal_id_ref=signals[2].id,
            paper_order_id_ref=paper_order.id,
            execution_mode=BoundaryExecutionMode.DRY_RUN,
            requested_action=ExecutionRequestedAction.PLACE_ORDER,
            trader_id_ref=traders[0].id,
            market_id_ref=market.id,
            outcome_id_ref=outcomes["Candidate A"].id,
            side="buy",
            requested_price=0.4178,
            requested_quantity=25.0,
            status=ExecutionRequestStatus.DRY_RUN_COMPLETED,
            validation_summary_json='{"checks":["control_status","execution_mode","signal_status","paper_order_status","trader_whitelist","market_whitelist","max_order_size","daily_trading_limit","pricing_availability","slippage_threshold","signer_profile"],"signer_mode":"mock"}',
            request_payload_json='{"execution_mode":"dry_run","requested_action":"place_order"}',
            response_payload_json='{"result":"dry_run_completed","external_call":false}',
            created_at=now - timedelta(minutes=4),
        )
        rejected_request = ExecutionRequest(
            signal_id_ref=signals[1].id,
            paper_order_id_ref=None,
            execution_mode=BoundaryExecutionMode.CONNECTOR_STUB,
            requested_action=ExecutionRequestedAction.CANCEL_ORDER,
            trader_id_ref=traders[1].id,
            market_id_ref=market.id,
            outcome_id_ref=outcomes["Candidate B"].id,
            side="sell",
            requested_price=0.38,
            requested_quantity=50.0,
            status=ExecutionRequestStatus.REJECTED,
            validation_summary_json='{"rejected":true,"reason":"Signal status is not valid for execution requests."}',
            request_payload_json='{"execution_mode":"connector_stub","requested_action":"cancel_order"}',
            response_payload_json=None,
            failure_reason="Signal status is not valid for execution requests.",
            created_at=now - timedelta(minutes=3),
        )
        stub_filled_request = ExecutionRequest(
            signal_id_ref=signals[2].id,
            paper_order_id_ref=paper_order.id,
            execution_mode=BoundaryExecutionMode.CONNECTOR_STUB,
            requested_action=ExecutionRequestedAction.PLACE_ORDER,
            trader_id_ref=traders[0].id,
            market_id_ref=market.id,
            outcome_id_ref=outcomes["Candidate A"].id,
            side="buy",
            requested_price=0.4195,
            requested_quantity=10.0,
            status=ExecutionRequestStatus.STUB_SUBMITTED,
            validation_summary_json='{"checks":["control_status","execution_mode","signal_status","paper_order_status","trader_whitelist","market_whitelist","max_order_size","daily_trading_limit","pricing_availability","slippage_threshold","signer_profile"],"signer_mode":"mock"}',
            request_payload_json='{"execution_mode":"connector_stub","requested_action":"place_order"}',
            response_payload_json='{"result":"stub_submitted","external_call":false}',
            created_at=now - timedelta(minutes=2),
        )
        stub_cancelled_request = ExecutionRequest(
            signal_id_ref=signals[2].id,
            paper_order_id_ref=paper_order.id,
            execution_mode=BoundaryExecutionMode.CONNECTOR_STUB,
            requested_action=ExecutionRequestedAction.CLOSE_POSITION,
            trader_id_ref=traders[0].id,
            market_id_ref=market.id,
            outcome_id_ref=outcomes["Candidate A"].id,
            side="sell",
            requested_price=0.4380,
            requested_quantity=5.0,
            status=ExecutionRequestStatus.STUB_SUBMITTED,
            validation_summary_json='{"checks":["control_status","execution_mode","signal_status","paper_order_status","trader_whitelist","market_whitelist","max_order_size","daily_trading_limit","pricing_availability","slippage_threshold","signer_profile"],"signer_mode":"mock"}',
            request_payload_json='{"execution_mode":"connector_stub","requested_action":"close_position"}',
            response_payload_json='{"result":"stub_submitted","external_call":false}',
            created_at=now - timedelta(minutes=1),
        )
        db.add_all([dry_run_request, rejected_request, stub_filled_request, stub_cancelled_request])
        db.flush()
        db.add_all(
            [
                ExecutionAuditLog(
                    execution_request_id_ref=dry_run_request.id,
                    event_type="request_created",
                    event_level=AuditEventLevel.INFO,
                    message="Seeded dry-run execution request created.",
                    metadata_json='{"seed":true}',
                    created_at=now - timedelta(minutes=4),
                ),
                ExecutionAuditLog(
                    execution_request_id_ref=dry_run_request.id,
                    event_type="preflight_validation",
                    event_level=AuditEventLevel.INFO,
                    message="Seeded dry-run request validated.",
                    metadata_json='{"valid":true}',
                    created_at=now - timedelta(minutes=4) + timedelta(seconds=5),
                ),
                ExecutionAuditLog(
                    execution_request_id_ref=dry_run_request.id,
                    event_type="execution_submitted",
                    event_level=AuditEventLevel.INFO,
                    message="Seeded dry-run request completed.",
                    metadata_json='{"result":"dry_run_completed"}',
                    created_at=now - timedelta(minutes=4) + timedelta(seconds=10),
                ),
                ExecutionAuditLog(
                    execution_request_id_ref=rejected_request.id,
                    event_type="preflight_validation",
                    event_level=AuditEventLevel.WARNING,
                    message="Seeded request rejected by preflight.",
                    metadata_json='{"valid":false}',
                    created_at=now - timedelta(minutes=3) + timedelta(seconds=5),
                ),
                ExecutionAuditLog(
                    execution_request_id_ref=stub_filled_request.id,
                    event_type="stub_submission",
                    event_level=AuditEventLevel.INFO,
                    message="Seeded connector-stub request submitted.",
                    metadata_json='{"venue":"polymarket_stub","status":"accepted"}',
                    created_at=now - timedelta(minutes=2) + timedelta(seconds=5),
                ),
                ExecutionAuditLog(
                    execution_request_id_ref=stub_cancelled_request.id,
                    event_type="stub_cancel",
                    event_level=AuditEventLevel.INFO,
                    message="Seeded connector-stub request cancelled.",
                    metadata_json='{"venue":"polymarket_stub","status":"cancelled"}',
                    created_at=now - timedelta(minutes=1) + timedelta(seconds=15),
                ),
            ]
        )
        db.flush()
        stub_filled_order = VenueOrder(
            execution_request_id_ref=stub_filled_request.id,
            venue_name=VenueName.POLYMARKET_STUB,
            venue_order_id=f"pmstub-exec-{stub_filled_request.id}-1",
            client_order_id=f"exec-{stub_filled_request.id}-1",
            action_type=VenueOrderActionType.PLACE,
            status=VenueOrderStatus.FILLED,
            request_payload_json='{"action_type":"place","external_call":false}',
            response_payload_json='{"status":"filled","external_call":false}',
            created_at=now - timedelta(minutes=2) + timedelta(seconds=5),
        )
        stub_cancelled_order = VenueOrder(
            execution_request_id_ref=stub_cancelled_request.id,
            venue_name=VenueName.POLYMARKET_STUB,
            venue_order_id=f"pmstub-exec-{stub_cancelled_request.id}-1",
            client_order_id=f"exec-{stub_cancelled_request.id}-1",
            action_type=VenueOrderActionType.CLOSE,
            status=VenueOrderStatus.CANCELLED,
            request_payload_json='{"action_type":"close","external_call":false}',
            response_payload_json='{"status":"cancelled","external_call":false}',
            created_at=now - timedelta(minutes=1) + timedelta(seconds=5),
        )
        db.add_all([stub_filled_order, stub_cancelled_order])
        db.flush()
        db.add_all(
            [
                VenueOrderEvent(
                    venue_order_id_ref=stub_filled_order.id,
                    event_type="submitted",
                    event_message="Seeded stub venue accepted place order.",
                    metadata_json='{"status":"accepted"}',
                    created_at=now - timedelta(minutes=2) + timedelta(seconds=5),
                ),
                VenueOrderEvent(
                    venue_order_id_ref=stub_filled_order.id,
                    event_type="status_update",
                    event_message="Seeded stub venue progressed to working.",
                    metadata_json='{"previous_status":"accepted","status":"working"}',
                    created_at=now - timedelta(minutes=2) + timedelta(seconds=10),
                ),
                VenueOrderEvent(
                    venue_order_id_ref=stub_filled_order.id,
                    event_type="status_update",
                    event_message="Seeded stub venue progressed to filled.",
                    metadata_json='{"previous_status":"working","status":"filled"}',
                    created_at=now - timedelta(minutes=2) + timedelta(seconds=15),
                ),
                VenueOrderEvent(
                    venue_order_id_ref=stub_cancelled_order.id,
                    event_type="submitted",
                    event_message="Seeded stub venue accepted close-position request.",
                    metadata_json='{"status":"accepted"}',
                    created_at=now - timedelta(minutes=1) + timedelta(seconds=5),
                ),
                VenueOrderEvent(
                    venue_order_id_ref=stub_cancelled_order.id,
                    event_type="cancelled",
                    event_message="Seeded stub venue cancelled order before fill.",
                    metadata_json='{"status":"cancelled"}',
                    created_at=now - timedelta(minutes=1) + timedelta(seconds=15),
                ),
            ]
        )
        db.add_all(
            [
                ConnectorProfile(
                    name="seed-polymarket-stub",
                    venue_name=VenueName.POLYMARKET_STUB,
                    mode=ConnectorProfileMode.STUB,
                    is_enabled=True,
                    is_default=True,
                    capabilities_json='{"place_order":true,"cancel_order":true,"get_order_status":true,"close_position":true,"health_check":true,"supports_partial_fill":false,"supports_market_close":true,"requires_signer":false,"requires_api_auth":false}',
                    config_schema_json='{"type":"object","properties":{"mode":{"const":"stub"}}}',
                    notes="Default stub connector profile for Phase 4 readiness checks.",
                ),
                ConnectorProfile(
                    name="seed-polymarket-disabled",
                    venue_name=VenueName.POLYMARKET_STUB,
                    mode=ConnectorProfileMode.DISABLED,
                    is_enabled=False,
                    is_default=False,
                    capabilities_json='{"health_check":true}',
                    config_schema_json='{"type":"object","properties":{"mode":{"const":"disabled"}}}',
                    notes="Disabled fallback connector profile for audit coverage.",
                ),
                ConnectorProfile(
                    name="seed-polymarket-future-live-metadata",
                    venue_name=VenueName.POLYMARKET_STUB,
                    mode=ConnectorProfileMode.FUTURE_LIVE,
                    is_enabled=False,
                    is_default=False,
                    capabilities_json='{"place_order":true,"cancel_order":true,"get_order_status":true,"close_position":true,"health_check":true,"requires_signer":true,"requires_api_auth":true}',
                    config_schema_json='{"type":"object","properties":{"mode":{"const":"future_live"}}}',
                    notes="Metadata-only future-live planning profile. Non-executable in Phase 4.",
                ),
                EnvironmentGuardrail(
                    environment_name="local",
                    allow_stub_execution=True,
                    allow_future_live_mode=False,
                    require_explicit_live_opt_in=True,
                    require_dual_confirmation=True,
                    require_readiness_pass=True,
                    emergency_stop_default_on=True,
                    metadata_json='{"phase":"4","live_disabled":true}',
                ),
            ]
        )
        db.flush()
        default_connector = db.query(ConnectorProfile).filter(ConnectorProfile.name == "seed-polymarket-stub").one()
        local_guardrail = db.query(EnvironmentGuardrail).filter(EnvironmentGuardrail.environment_name == "local").one()
        db.add_all(
            [
                ReadinessReport(
                    connector_profile_id_ref=default_connector.id,
                    signer_profile_id_ref=active_signer.id,
                    report_name="seed-polymarket-stub-readiness",
                    status=ReadinessStatus.PASS,
                    checks_total=10,
                    checks_passed=10,
                    checks_failed=0,
                    checks_warning=0,
                    result_json='{"checks":[{"name":"connector_exists","status":"pass"},{"name":"connector_not_executable_live","status":"pass"}],"capabilities":{"place_order":true,"cancel_order":true,"get_order_status":true,"close_position":true,"health_check":true}}',
                    notes="Seeded Phase 4 readiness report for the default stub profile.",
                    generated_at=now - timedelta(seconds=30),
                ),
                ConfigAuditLog(
                    actor="seed",
                    config_type="connector_profile",
                    reference_id=default_connector.id,
                    action_type="create",
                    before_json=None,
                    after_json='{"name":"seed-polymarket-stub","mode":"stub","is_enabled":true,"is_default":true}',
                    notes="Seeded connector profile creation audit event.",
                ),
                ConfigAuditLog(
                    actor="seed",
                    config_type="environment_guardrail",
                    reference_id=local_guardrail.id,
                    action_type="create",
                    before_json=None,
                    after_json='{"environment_name":"local","allow_stub_execution":true,"allow_future_live_mode":false,"emergency_stop_default_on":true}',
                    notes="Seeded environment guardrail creation audit event.",
                ),
                ThreatModelEntry(
                    category=ThreatCategory.EXECUTION,
                    title="Seed accidental mode escalation",
                    description="Future connector mode could be escalated accidentally without strong policy enforcement.",
                    attack_scenario="An operator attempts to enable a non-stub connector profile.",
                    impact_level=ImpactLevel.CRITICAL,
                    likelihood_level=LikelihoodLevel.MEDIUM,
                    mitigation_status=MitigationStatus.IMPLEMENTED,
                    mitigations_json='["Environment guardrails block future_live enablement","Execution service rejects non-stub activation"]',
                    residual_risk_notes="Future-live remains metadata-only.",
                ),
                ThreatModelEntry(
                    category=ThreatCategory.DEPLOYMENT,
                    title="Seed emergency-stop posture",
                    description="Deployments are riskier if emergency-stop defaults are disabled.",
                    attack_scenario="An environment starts with permissive execution posture.",
                    impact_level=ImpactLevel.HIGH,
                    likelihood_level=LikelihoodLevel.LOW,
                    mitigation_status=MitigationStatus.IMPLEMENTED,
                    mitigations_json='["Environment guardrails require emergency_stop_default_on"]',
                    residual_risk_notes=None,
                ),
                OperationalRunbook(
                    name="Emergency Stop Procedure",
                    runbook_type=RunbookType.EMERGENCY_STOP,
                    version="1.0",
                    content_markdown="# Emergency Stop\n\n1. Trigger emergency stop.\n2. Verify control status.\n3. Audit recent execution requests.",
                    is_active=True,
                ),
                OperationalRunbook(
                    name="Rollback Procedure",
                    runbook_type=RunbookType.ROLLBACK,
                    version="1.0",
                    content_markdown="# Rollback\n\n1. Revert config changes.\n2. Re-run readiness checks.\n3. Confirm stub-only state.",
                    is_active=True,
                ),
                OperationalRunbook(
                    name="Config Change Review",
                    runbook_type=RunbookType.CONFIG_CHANGE,
                    version="1.0",
                    content_markdown="# Config Review\n\n1. Review audit logs.\n2. Validate guardrails.\n3. Confirm operator approval.",
                    is_active=True,
                ),
                OperationalRunbook(
                    name="Future Connector Review",
                    runbook_type=RunbookType.CONNECTOR_REVIEW,
                    version="1.0",
                    content_markdown="# Future Connector Review\n\n1. Confirm non-live state.\n2. Review threat model.\n3. Review deployment checklist blockers.",
                    is_active=True,
                ),
                DeploymentChecklist(
                    name="local-pre-deploy",
                    environment_name="local",
                    checklist_type=DeploymentChecklistType.PRE_DEPLOY,
                    status=ChecklistStatus.PASS,
                    items_total=4,
                    items_passed=4,
                    items_failed=0,
                    items_warning=0,
                    result_json='{"items":[{"name":"guardrails_present","status":"pass"},{"name":"stub_only_execution","status":"pass"}]}',
                    notes="Seeded pre-deploy checklist.",
                    generated_at=now - timedelta(seconds=20),
                ),
                DeploymentChecklist(
                    name="local-incident-readiness",
                    environment_name="local",
                    checklist_type=DeploymentChecklistType.INCIDENT_READINESS,
                    status=ChecklistStatus.WARNING,
                    items_total=4,
                    items_passed=3,
                    items_failed=0,
                    items_warning=1,
                    result_json='{"items":[{"name":"linked_runbooks_available","status":"warning"}]}',
                    notes="Seeded incident-readiness checklist.",
                    generated_at=now - timedelta(seconds=15),
                ),
                SecurityReviewReport(
                    report_name="local-security-review",
                    environment_name="local",
                    overall_status=ChecklistStatus.WARNING,
                    findings_total=3,
                    findings_critical=1,
                    findings_high=1,
                    findings_medium=1,
                    findings_low=0,
                    report_json='{"findings":[{"title":"Seed accidental mode escalation","severity":"critical"},{"title":"Seed emergency-stop posture","severity":"high"}],"blockers_for_future_connector":["No live connector implementation exists"]}',
                    notes="Seeded Phase 4.5 security review.",
                    generated_at=now - timedelta(seconds=10),
                ),
            ]
        )
        portfolio_config = PortfolioConfig(
            name="seed-shadow-portfolio",
            is_active=True,
            starting_capital=500.0,
            max_total_exposure=300.0,
            max_open_positions=3,
            max_exposure_per_market=150.0,
            max_exposure_per_trader=200.0,
        )
        risk_config = ShadowRiskConfig(
            name="seed-shadow-risk",
            is_active=True,
            daily_loss_limit=80.0,
            max_drawdown_limit=0.25,
            max_consecutive_losses=3,
            halt_on_security_warning=False,
            halt_on_readiness_fail=False,
            halt_on_connector_health_fail=False,
            auto_stop_on_limit_breach=True,
        )
        copytrade_config = CopyTradeConfig(
            name="seed-shadow-copytrade",
            is_active=True,
            sizing_mode="fixed_amount",
            fixed_order_amount=40.0,
            portfolio_pct_per_trade=0.05,
            source_position_pct=0.2,
            max_order_amount=75.0,
            min_order_amount=10.0,
            slippage_buffer_pct=0.01,
            follow_delay_ms=1200,
        )
        db.add_all([portfolio_config, risk_config, copytrade_config])
        db.flush()
        exit_policy = ExitPolicyConfig(
            name="seed-default-exit-policy",
            is_active=True,
            legacy_exit_mode=LegacyExitMode.TIMED_EXIT,
            timed_exit_hours=6,
            profit_take_pct=0.08,
            stop_loss_pct=0.04,
            max_legacy_positions=2,
            force_close_on_rotation=False,
            force_close_on_halt=True,
            force_close_on_market_disable=True,
        )
        db.add(exit_policy)
        db.flush()
        virtual_account = VirtualAccount(
            name="seed-shadow-account",
            base_currency="USDC",
            starting_capital=500.0,
            cash_balance=457.6,
            reserved_balance=0.0,
            equity=459.82,
            realized_pnl=0.0,
            unrealized_pnl=2.22,
            max_drawdown_pct=0.08036,
            daily_pnl=2.22,
            is_halted=False,
        )
        db.add(virtual_account)
        db.flush()
        db.add_all(
            [
                VirtualLedgerEntry(
                    virtual_account_id_ref=virtual_account.id,
                    entry_type="deposit",
                    reference_type="virtual_account",
                    reference_id=virtual_account.id,
                    amount=500.0,
                    balance_after=500.0,
                    metadata_json='{"seed":true}',
                    created_at=now - timedelta(hours=3),
                ),
                VirtualLedgerEntry(
                    virtual_account_id_ref=virtual_account.id,
                    entry_type="fill",
                    reference_type="paper_order",
                    reference_id=paper_order.id,
                    amount=-41.78,
                    balance_after=458.22,
                    metadata_json='{"seed":true,"trade_id":"trade-001"}',
                    created_at=signal_time_alpha + timedelta(seconds=4),
                ),
                VirtualLedgerEntry(
                    virtual_account_id_ref=virtual_account.id,
                    entry_type="fee",
                    reference_type="paper_fill",
                    reference_id=paper_order.id,
                    amount=-0.62,
                    balance_after=457.6,
                    metadata_json='{"seed":true,"trade_id":"trade-001"}',
                    created_at=signal_time_alpha + timedelta(seconds=5),
                ),
            ]
        )
        db.add(
            VirtualAccountSnapshot(
                virtual_account_id_ref=virtual_account.id,
                snapshot_time=now - timedelta(minutes=10),
                cash_balance=457.6,
                reserved_balance=0.0,
                equity=459.82,
                realized_pnl=0.0,
                unrealized_pnl=2.22,
                drawdown_pct=0.08036,
                daily_pnl=2.22,
                open_positions_count=1,
                created_at=now - timedelta(minutes=10),
            )
        )
        db.add_all(
            [
                TraderOverride(
                    trader_id_ref=traders[0].id,
                    is_enabled=True,
                    sizing_multiplier=1.2,
                    max_order_amount_override=60.0,
                    disable_following=False,
                    notes="Seed prefer alpha trader.",
                ),
                TraderOverride(
                    trader_id_ref=traders[1].id,
                    is_enabled=True,
                    sizing_multiplier=0.8,
                    max_order_amount_override=35.0,
                    disable_following=True,
                    notes="Seed temporarily disable beta trader.",
                ),
                MarketOverride(
                    market_id_ref=market.id,
                    is_enabled=True,
                    disable_following=False,
                    max_order_amount_override=70.0,
                    notes="Seed market cap.",
                ),
                ExternalSyncState(
                    source_name="polymarket",
                    entity_type="wallet",
                    entity_key=traders[0].wallet_address.lower(),
                    last_synced_at=now - timedelta(minutes=3),
                    cursor_json='{"trade_count":1,"position_count":1}',
                    updated_at=now - timedelta(minutes=3),
                ),
            ]
        )
        db.flush()
        selection_profile = TraderSelectionProfile(
            name="seed-shadow-selection",
            is_active=True,
            min_score_to_follow=55.0,
            min_recent_trades=3,
            min_win_rate_7d=0.45,
            min_roi_7d=0.0,
            max_drawdown_threshold=0.35,
            max_allowed_staleness_hours=72,
            max_active_traders=1,
            rotation_cooldown_hours=12,
            prefer_shadow_performance=True,
        )
        db.add(selection_profile)
        db.flush()
        db.add_all(
            [
                PositionLifecycleState(
                    paper_position_id_ref=active_follow_position.id,
                    lifecycle_state=PositionLifecycleStateType.ACTIVE_FOLLOW,
                    source_trader_id_ref=traders[0].id,
                    selection_state_at_open="active",
                    managed_by_exit_policy=True,
                ),
                PositionLifecycleState(
                    paper_position_id_ref=legacy_position.id,
                    lifecycle_state=PositionLifecycleStateType.LEGACY,
                    source_trader_id_ref=traders[1].id,
                    selection_state_at_open="active",
                    became_legacy_at=now - timedelta(hours=8),
                    close_policy_reason="trader_rotated_out",
                    managed_by_exit_policy=True,
                ),
                TraderSelectionState(
                    trader_id_ref=traders[0].id,
                    profile_id_ref=selection_profile.id,
                    state="active",
                    score=82.4,
                    score_components_json='{"roi_7d":0.081,"win_rate_7d":0.71,"shadow_return_pct":0.053,"final_score":82.4}',
                    selection_reason="最近表現和 shadow relevance 都夠穩，先放在 active follow set。",
                    last_evaluated_at=now - timedelta(minutes=2),
                    last_state_changed_at=now - timedelta(minutes=2),
                    cooldown_until=now + timedelta(hours=12),
                ),
                TraderSelectionState(
                    trader_id_ref=traders[1].id,
                    profile_id_ref=selection_profile.id,
                    state="watchlist",
                    score=48.3,
                    score_components_json='{"roi_7d":0.021,"win_rate_7d":0.5,"shadow_return_pct":0.0,"final_score":48.3}',
                    selection_reason="有參考價值，但最近強度還不夠，不先放進 active。",
                    last_evaluated_at=now - timedelta(minutes=2),
                    last_state_changed_at=now - timedelta(minutes=2),
                    cooldown_until=now + timedelta(hours=12),
                ),
                TraderRotationEvent(
                    trader_id_ref=traders[0].id,
                    profile_id_ref=selection_profile.id,
                    previous_state="watchlist",
                    new_state="active",
                    trigger_type="score_upgrade",
                    reason="最近表現和 shadow relevance 都夠穩，升到 active。",
                    details_json='{"final_score":82.4}',
                    created_at=now - timedelta(minutes=2),
                ),
                TraderRotationEvent(
                    trader_id_ref=traders[1].id,
                    profile_id_ref=selection_profile.id,
                    previous_state="active",
                    new_state="watchlist",
                    trigger_type="score_drop",
                    reason="最近表現略降，先回 watchlist 觀察。",
                    details_json='{"final_score":48.3}',
                    created_at=now - timedelta(minutes=1),
                ),
            ]
        )
        db.add_all(
            [
                PositionExitEvent(
                    paper_position_id_ref=legacy_position.id,
                    event_type=PositionExitEventType.MARKED_LEGACY,
                    reason="來源 trader 已經掉出 active follow set，這筆改列為 legacy。",
                    details_json='{"source_trader_id":2}',
                    created_at=now - timedelta(hours=8),
                ),
                PositionExitEvent(
                    paper_position_id_ref=legacy_position.id,
                    event_type=PositionExitEventType.CLOSE_TRIGGERED,
                    reason="這筆 legacy position 已符合 timed_exit 條件。",
                    details_json='{"legacy_exit_mode":"timed_exit"}',
                    created_at=now - timedelta(minutes=30),
                ),
            ]
        )
        analytics = PortfolioAnalyticsService(db)
        analytics.create_snapshot(snapshot_time=now - timedelta(minutes=15))
        analytics.create_snapshot(snapshot_time=now)
        analytics.compute_and_store_attributions(attribution_time=now)
        analytics.compute_and_store_diagnostics(diagnostic_time=now)

        evaluation_report = EvaluationReport(
            name="seed-strategy-snapshot",
            report_type=EvaluationReportType.STRATEGY_SNAPSHOT,
            status=EvaluationReportStatus.COMPLETED,
            from_time=now - timedelta(days=1),
            to_time=now,
            subject_type="shadow_period",
            subject_ids_json="[]",
            summary_json='{"subject_label":"seed-shadow-period","metrics":{"final_equity":459.82,"realized_pnl":0.0,"unrealized_pnl":2.22,"pnl_pct":-0.08036,"max_drawdown_pct":0.08036,"win_rate":0.5,"total_followed_trades":1,"total_skipped_trades":1,"total_risk_rejections":1,"total_rotation_events":2,"average_position_size":41.78,"average_exposure":2.22,"halt_triggered_count":0,"active_trader_churn":2.0},"top_contributing_traders":[{"trader_id":1,"display_name":"Alpha Research","pnl_contribution":2.1,"trade_count":1,"win_rate":1.0}],"worst_contributing_traders":[{"trader_id":2,"display_name":"Beta Macro","pnl_contribution":-0.6,"trade_count":1,"win_rate":0.0}],"recommendation_hint":"Seed shadow summary looks stable enough for demo review."}',
            notes="Seeded evaluation snapshot for demo and API inspection.",
        )
        db.add(evaluation_report)
        db.flush()
        db.add_all(
            [
                EvaluationMetric(
                    evaluation_report_id_ref=evaluation_report.id,
                    metric_name="final_equity",
                    metric_value=459.82,
                ),
                EvaluationMetric(
                    evaluation_report_id_ref=evaluation_report.id,
                    metric_name="pnl_pct",
                    metric_value=-0.08036,
                ),
                EvaluationMetric(
                    evaluation_report_id_ref=evaluation_report.id,
                    metric_name="max_drawdown_pct",
                    metric_value=0.08036,
                ),
            ]
        )
        db.add(
            ConfigComparisonRun(
                name="seed-baseline-vs-candidate",
                baseline_config_json='{"portfolio":{"max_total_exposure":300.0},"copytrade":{"fixed_order_amount":40.0},"selection_profile":{"max_active_traders":1}}',
                candidate_config_json='{"portfolio":{"max_total_exposure":260.0},"copytrade":{"fixed_order_amount":32.0},"selection_profile":{"max_active_traders":2}}',
                replay_run_ids_json='{"baseline":[1],"candidate":[2]}',
                comparison_summary_json='{"baseline":{"label":"baseline","run_ids":[1],"metrics":{"pnl_pct":0.021,"max_drawdown_pct":0.11,"total_risk_rejections":1.0,"active_trader_churn":1.0}},"candidate":{"label":"candidate","run_ids":[2],"metrics":{"pnl_pct":0.018,"max_drawdown_pct":0.06,"total_risk_rejections":0.0,"active_trader_churn":2.0}},"winners":{"better_pnl":"baseline","lower_drawdown":"candidate","lower_risk_rejections":"candidate","more_stable":"candidate"},"recommendation_hint":"candidate 比較穩，但 baseline 的報酬略高。"}',
            )
        )
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed()
