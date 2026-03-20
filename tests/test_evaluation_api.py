from datetime import timedelta

from app.models.shadow import CopyTradeConfig

def _replay_payload(trade, *, starting_capital_override: float, run_name: str) -> dict[str, object]:
    return {
        "from_time": (trade.executed_at - timedelta(minutes=1)).isoformat(),
        "to_time": (trade.executed_at + timedelta(minutes=1)).isoformat(),
        "trader_ids": [trade.trader_id],
        "starting_capital_override": starting_capital_override,
        "reset_virtual_account_before_run": True,
        "run_name": run_name,
    }


def test_evaluation_api_endpoints(client, db_session, shadow_dataset):
    trade = shadow_dataset["trade"]
    trade.realized_pnl = 4.0
    db_session.add(trade)
    config = db_session.query(CopyTradeConfig).filter(CopyTradeConfig.is_active.is_(True)).one()
    config.fixed_order_amount = 80.0
    db_session.add(config)
    db_session.commit()

    run_a = client.post("/api/shadow/replay/run", json=_replay_payload(trade, starting_capital_override=500.0, run_name="eval-a"))
    config.fixed_order_amount = 20.0
    db_session.add(config)
    db_session.commit()
    run_b = client.post("/api/shadow/replay/run", json=_replay_payload(trade, starting_capital_override=500.0, run_name="eval-b"))
    assert run_a.status_code == 201
    assert run_b.status_code == 201
    run_a_id = run_a.json()["id"]
    run_b_id = run_b.json()["id"]

    replay_summary = client.post("/api/shadow/evaluation/replay-summary", json={"replay_run_id": run_a_id, "name": "summary-a"})
    assert replay_summary.status_code == 201
    report_id = replay_summary.json()["id"]
    assert replay_summary.json()["summary"]["subject_id"] == run_a_id

    compare_runs = client.post(
        "/api/shadow/evaluation/compare-runs",
        json={"replay_run_ids": [run_a_id, run_b_id], "name": "compare-ab"},
    )
    assert compare_runs.status_code == 201
    assert compare_runs.json()["summary"]["best_by"]["pnl_pct"]["run_id"] == run_b_id

    compare_configs = client.post(
        "/api/shadow/evaluation/compare-configs",
        json={
            "name": "baseline-vs-candidate",
            "baseline_config": {"copytrade": {"fixed_order_amount": 50.0}},
            "candidate_config": {"copytrade": {"fixed_order_amount": 25.0}},
            "baseline_run_ids": [run_a_id],
            "candidate_run_ids": [run_b_id],
        },
    )
    assert compare_configs.status_code == 201
    assert "comparison_summary" in compare_configs.json()

    reports = client.get("/api/shadow/evaluation/reports")
    assert reports.status_code == 200
    assert any(item["id"] == report_id for item in reports.json())

    detail = client.get(f"/api/shadow/evaluation/reports/{report_id}")
    assert detail.status_code == 200
    assert detail.json()["id"] == report_id
    assert len(detail.json()["metrics"]) >= 1

    latest = client.get("/api/shadow/evaluation/latest")
    assert latest.status_code == 200
    assert latest.json()["latest_report"] is not None


def test_self_overview_includes_latest_evaluation_summary(client, db_session, shadow_dataset):
    trade = shadow_dataset["trade"]
    replay_response = client.post("/api/shadow/replay/run", json=_replay_payload(trade, starting_capital_override=500.0, run_name="overview-replay"))
    run_id = replay_response.json()["id"]
    client.post("/api/shadow/evaluation/replay-summary", json={"replay_run_id": run_id, "name": "overview-summary"})
    client.post(
        "/api/shadow/evaluation/compare-configs",
        json={
            "name": "overview-config-compare",
            "baseline_config": {"portfolio": {"max_total_exposure": 300.0}},
            "candidate_config": {"portfolio": {"max_total_exposure": 250.0}},
            "baseline_run_ids": [run_id],
            "candidate_run_ids": [run_id],
        },
    )

    response = client.get("/api/self/overview")
    assert response.status_code == 200
    payload = response.json()
    assert payload["latest_evaluation_status"] == "completed"
    assert payload["latest_evaluation_type"] is not None
    assert payload["latest_config_comparison_hint"] is not None
