from datetime import UTC, datetime

from app.core.enums import ControlStatus, HealthStatus
from app.models.execution import ExecutionRequest
from app.models.shadow import VirtualAccount, VirtualLedgerEntry
from app.models.position_lifecycle import PositionExitEvent
from app.models.safety_review import SecurityReviewReport
from app.models.strategy import StrategyConfig
from app.models.system import SystemHealthLog
from app.models.trader import TraderSnapshot
from app.services.position_lifecycle_service import PositionLifecycleService
from app.services.paper_execution_service import PaperExecutionService
from app.services.live_shadow_runner import LiveShadowRunnerService
from app.services.trader_selection_service import TraderSelectionService


def test_self_overview_endpoint_aggregates_key_system_areas(client, db_session, execution_dataset):
    signal = execution_dataset["signal"]
    PaperExecutionService(db_session).execute_approved_signal(signal, actor="self-overview-test")
    db_session.add(
        ExecutionRequest(
            signal_id_ref=signal.id,
            execution_mode="dry_run",
            requested_action="place_order",
            trader_id_ref=execution_dataset["trader"].id,
            market_id_ref=execution_dataset["market"].id,
            outcome_id_ref=execution_dataset["outcome"].id,
            side="buy",
            requested_price=0.61,
            requested_quantity=10.0,
            status="rejected",
            failure_reason="Signal status is not valid for execution requests.",
        )
    )
    db_session.add(
        SecurityReviewReport(
            report_name="local-security-review",
            environment_name="local",
            overall_status="warning",
            findings_total=2,
            findings_critical=0,
            findings_high=1,
            findings_medium=1,
            findings_low=0,
            report_json="{}",
            notes="fixture",
            generated_at=datetime.now(UTC),
        )
    )
    db_session.add(
        VirtualAccount(
            name="fixture-shadow-account",
            base_currency="USDC",
            starting_capital=500.0,
            cash_balance=450.0,
            reserved_balance=0.0,
            equity=452.5,
            realized_pnl=0.0,
            unrealized_pnl=2.5,
            max_drawdown_pct=0.095,
            daily_pnl=2.5,
            is_halted=False,
        )
    )
    db_session.add(
        TraderSnapshot(
            trader_id=execution_dataset["trader"].id,
            realized_pnl=6.0,
            unrealized_pnl=1.5,
            win_rate=0.7,
            average_position_size=35.0,
            open_positions=1,
            score=84.0,
            roi_7d=0.06,
            roi_30d=0.11,
            win_rate_7d=0.68,
            win_rate_30d=0.7,
            recent_trade_count=5,
            score_decay_factor=0.97,
            last_trade_at=execution_dataset["source_trade"].executed_at,
        )
    )
    db_session.commit()
    TraderSelectionService(db_session).evaluate_all()
    db_session.add(LiveShadowRunnerService(db_session)._state("default-live-shadow-runner"))
    db_session.commit()

    response = client.get("/api/self/overview")
    assert response.status_code == 200
    payload = response.json()
    assert payload["open_position_count"] >= 1
    assert payload["recent_execution_issue_count"] >= 1
    assert payload["latest_security_review_status"] == "warning"
    assert isinstance(payload["recent_signal_status_counts"], dict)
    assert "requires_attention" in payload
    assert "latest_replay_status" in payload
    assert "latest_evaluation_status" in payload
    assert "latest_config_comparison_hint" in payload
    assert "shadow_runner_status" in payload
    assert payload["virtual_account"]["equity"] == 452.5
    assert payload["active_trader_count"] >= 1


def test_self_monitor_surfaces_legacy_position_counts(client, db_session, shadow_dataset):
    service = shadow_dataset["service"]
    trade = shadow_dataset["trade"]
    assert service.process_trade(trade) is True

    selection_state = TraderSelectionService(db_session).active_state_for_trader(trade.trader_id)
    selection_state.state = "watchlist"
    db_session.add(selection_state)
    db_session.commit()
    PositionLifecycleService(db_session).sync_lifecycle_states()

    overview = client.get("/api/self/overview")
    assert overview.status_code == 200
    payload = overview.json()
    assert payload["legacy_position_count"] >= 1
    assert payload["recent_exit_policy_event_count"] >= 1


def test_self_overview_endpoint_handles_sparse_state(client):
    response = client.get("/api/self/overview")
    assert response.status_code == 200
    payload = response.json()
    assert payload["recent_signal_total"] == 0
    assert payload["open_position_count"] == 0
    assert payload["recent_execution_issue_count"] == 0


def test_self_recent_endpoint_orders_cross_layer_events_by_recency(client, db_session, execution_dataset):
    signal = execution_dataset["signal"]
    db_session.add(
        SystemHealthLog(
            component="api",
            status=HealthStatus.DEGRADED,
            message="Latency is elevated.",
            created_at=datetime.now(UTC),
        )
    )
    db_session.add(
        ExecutionRequest(
            signal_id_ref=signal.id,
            execution_mode="dry_run",
            requested_action="place_order",
            trader_id_ref=execution_dataset["trader"].id,
            market_id_ref=execution_dataset["market"].id,
            outcome_id_ref=execution_dataset["outcome"].id,
            side="buy",
            requested_price=0.61,
            requested_quantity=10.0,
            status="dry_run_completed",
        )
    )
    control = db_session.query(StrategyConfig).filter(StrategyConfig.config_key == "system_control_status").one()
    control.config_value = ControlStatus.EMERGENCY_STOPPED
    db_session.add(control)
    db_session.add(
        VirtualAccount(
            name="recent-shadow-account",
            base_currency="USDC",
            starting_capital=500.0,
            cash_balance=480.0,
            reserved_balance=0.0,
            equity=480.0,
            realized_pnl=0.0,
            unrealized_pnl=0.0,
            max_drawdown_pct=0.04,
            daily_pnl=0.0,
            is_halted=False,
        )
    )
    db_session.commit()
    account = db_session.query(VirtualAccount).filter(VirtualAccount.name == "recent-shadow-account").one()
    db_session.add(
        VirtualLedgerEntry(
            virtual_account_id_ref=account.id,
            entry_type="fill",
            reference_type="paper_order",
            reference_id=123,
            amount=-20.0,
            balance_after=460.0,
            metadata_json='{"fixture":"shadow"}',
            created_at=datetime.now(UTC),
        )
    )
    db_session.commit()
    TraderSelectionService(db_session).evaluate_all()

    response = client.get("/api/self/recent?limit=5")
    assert response.status_code == 200
    payload = response.json()
    assert payload["total_items"] >= 1
    created_at_values = [datetime.fromisoformat(item["created_at"].replace("Z", "+00:00")) for item in payload["items"]]
    assert created_at_values == sorted(created_at_values, reverse=True)
    assert any(item["source"] == "execution" for item in payload["items"])
    assert any(item["source"] == "system" for item in payload["items"])
    assert any(item["source"] == "shadow" for item in payload["items"])
    assert any(item["source"] == "selection" for item in payload["items"])


def test_self_recent_includes_position_lifecycle_activity(client, db_session, shadow_dataset):
    service = shadow_dataset["service"]
    trade = shadow_dataset["trade"]
    assert service.process_trade(trade) is True

    selection_state = TraderSelectionService(db_session).active_state_for_trader(trade.trader_id)
    selection_state.state = "watchlist"
    db_session.add(selection_state)
    db_session.commit()
    PositionLifecycleService(db_session).sync_lifecycle_states()
    lifecycle_state = PositionLifecycleService(db_session).list_states(legacy_only=True)[0]
    db_session.add(
        PositionExitEvent(
            paper_position_id_ref=lifecycle_state.paper_position_id_ref,
            event_type="close_triggered",
            reason="fixture exit trigger",
            details_json="{}",
            created_at=datetime.now(UTC),
        )
    )
    db_session.commit()

    response = client.get("/api/self/recent?limit=10")
    assert response.status_code == 200
    assert any(item["source"] == "position_lifecycle" for item in response.json()["items"])


def test_self_recent_endpoint_handles_empty_state(client):
    response = client.get("/api/self/recent")
    assert response.status_code == 200
    payload = response.json()
    assert payload["items"] == []
    assert payload["total_items"] == 0
