from datetime import UTC, datetime, timedelta

from app.models.shadow import CopyTradeConfig
from app.schemas.shadow import CompareConfigsRequest, CompareReplayRunsRequest, ReplayEvaluationSummaryRequest, ReplayRunCreateRequest
from app.services.config_comparison_service import ConfigComparisonService
from app.services.evaluation_service import EvaluationService
from app.services.replay_service import ReplayService


def _create_replay(db_session, trade, *, name: str, starting_capital_override: float) -> int:
    payload = ReplayRunCreateRequest(
        from_time=trade.executed_at - timedelta(minutes=1),
        to_time=trade.executed_at + timedelta(minutes=1),
        trader_ids=[trade.trader_id],
        starting_capital_override=starting_capital_override,
        reset_virtual_account_before_run=True,
        run_name=name,
    )
    run = ReplayService(db_session).create_and_run(payload)
    return run.id


def test_evaluation_service_generates_replay_summary_metrics(db_session, shadow_dataset):
    trade = shadow_dataset["trade"]
    trade.realized_pnl = 4.0
    db_session.add(trade)
    db_session.commit()
    run_id = _create_replay(db_session, trade, name="eval-run", starting_capital_override=500.0)

    report = EvaluationService(db_session).summarize_replay_run(
        ReplayEvaluationSummaryRequest(replay_run_id=run_id, name="Replay Eval", notes=None)
    )

    assert report.report_type == "strategy_snapshot"
    assert report.summary["metrics"]["total_followed_trades"] == 1
    assert report.summary["metrics"]["pnl_pct"] <= 0
    assert "active_follow_pnl" in report.summary["metrics"]
    assert "legacy_position_pnl" in report.summary["metrics"]
    assert report.summary["top_contributing_traders"][0]["trader_id"] == trade.trader_id


def test_evaluation_service_compares_runs_deterministically(db_session, shadow_dataset):
    trade = shadow_dataset["trade"]
    trade.realized_pnl = 5.0
    db_session.add(trade)
    config = db_session.query(CopyTradeConfig).filter(CopyTradeConfig.is_active.is_(True)).one()
    config.fixed_order_amount = 80.0
    db_session.add(config)
    db_session.commit()
    run_a = _create_replay(db_session, trade, name="run-a", starting_capital_override=500.0)
    config.fixed_order_amount = 20.0
    db_session.add(config)
    db_session.commit()
    run_b = _create_replay(db_session, trade, name="run-b", starting_capital_override=500.0)

    report = EvaluationService(db_session).compare_replay_runs(
        CompareReplayRunsRequest(replay_run_ids=[run_a, run_b], name="Compare", notes=None)
    )

    assert report.report_type == "replay_comparison"
    assert report.summary["best_by"]["pnl_pct"]["run_id"] == run_b
    run_a_metrics = next(item["metrics"] for item in report.summary["subjects"] if item["subject_id"] == run_a)
    run_b_metrics = next(item["metrics"] for item in report.summary["subjects"] if item["subject_id"] == run_b)
    assert run_a_metrics["average_position_size"] > run_b_metrics["average_position_size"]
    assert len(report.summary["subjects"]) == 2


def test_config_comparison_service_summarizes_baseline_vs_candidate(db_session, shadow_dataset):
    trade = shadow_dataset["trade"]
    trade.realized_pnl = 3.0
    db_session.add(trade)
    config = db_session.query(CopyTradeConfig).filter(CopyTradeConfig.is_active.is_(True)).one()
    config.fixed_order_amount = 80.0
    db_session.add(config)
    db_session.commit()
    baseline_run = _create_replay(db_session, trade, name="baseline-run", starting_capital_override=500.0)
    config.fixed_order_amount = 20.0
    db_session.add(config)
    db_session.commit()
    candidate_run = _create_replay(db_session, trade, name="candidate-run", starting_capital_override=500.0)

    result = ConfigComparisonService(db_session).compare(
        CompareConfigsRequest(
            name="baseline-vs-candidate",
            baseline_config={"copytrade": {"fixed_order_amount": 50.0}},
            candidate_config={"copytrade": {"fixed_order_amount": 25.0}},
            baseline_run_ids=[baseline_run],
            candidate_run_ids=[candidate_run],
            notes=None,
        )
    )

    assert result.name == "baseline-vs-candidate"
    assert result.comparison_summary["winners"]["better_pnl"] == "candidate"
    assert "recommendation_hint" in result.comparison_summary


def test_evaluation_service_handles_sparse_shadow_period(db_session):
    summary = EvaluationService(db_session).compute_shadow_period_summary(
        datetime.now(UTC) - timedelta(hours=1),
        datetime.now(UTC),
    )

    assert summary["metrics"]["final_equity"] == 0.0
    assert summary["top_contributing_traders"] == []


def test_evaluation_service_shadow_period_includes_lifecycle_metrics(db_session, shadow_dataset):
    service = shadow_dataset["service"]
    trade = shadow_dataset["trade"]
    service.process_trade(trade)

    summary = EvaluationService(db_session).compute_shadow_period_summary(
        trade.executed_at - timedelta(minutes=1),
        datetime.now(UTC),
    )

    assert "active_follow_pnl" in summary["metrics"]
    assert "legacy_position_count" in summary["metrics"]
    assert "forced_close_count" in summary["metrics"]
