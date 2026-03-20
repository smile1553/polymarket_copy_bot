def test_portfolio_endpoints(client, analytics_dataset):
    summary_response = client.get("/api/portfolio/summary")
    assert summary_response.status_code == 200
    summary = summary_response.json()
    assert summary["open_position_count"] == 1
    assert summary["total_exposure"] > 0

    snapshots_response = client.get("/api/portfolio/snapshots")
    assert snapshots_response.status_code == 200
    snapshots = snapshots_response.json()
    assert len(snapshots) == 2

    drawdown_response = client.get("/api/portfolio/drawdown")
    assert drawdown_response.status_code == 200
    assert drawdown_response.json()["max_drawdown"] >= 0

    attribution_response = client.get("/api/portfolio/attribution?attribution_type=trader")
    assert attribution_response.status_code == 200
    attribution = attribution_response.json()
    assert len(attribution) >= 1
    assert attribution[0]["attribution_type"] == "trader"


def test_diagnostics_and_detail_enrichment_endpoints(client, analytics_dataset):
    trader = analytics_dataset["trader"]
    signal = analytics_dataset["signal"]
    market = analytics_dataset["market"]

    trader_diag_response = client.get(f"/api/diagnostics/traders?trader_id={trader.id}")
    assert trader_diag_response.status_code == 200
    assert len(trader_diag_response.json()) >= 1

    market_diag_response = client.get(f"/api/diagnostics/markets?market_id={market.id}")
    assert market_diag_response.status_code == 200
    assert len(market_diag_response.json()) >= 1

    category_diag_response = client.get("/api/diagnostics/categories?category=test")
    assert category_diag_response.status_code == 200
    assert len(category_diag_response.json()) >= 1

    signal_diag_response = client.get("/api/diagnostics/signals")
    assert signal_diag_response.status_code == 200

    trader_detail_response = client.get(f"/api/traders/{trader.id}")
    assert trader_detail_response.status_code == 200
    trader_detail = trader_detail_response.json()
    assert trader_detail["paper_performance_summary"]["filled_orders"] >= 1
    assert isinstance(trader_detail["recent_diagnostics"], list)

    signal_detail_response = client.get(f"/api/signals/{signal.id}")
    assert signal_detail_response.status_code == 200
    signal_detail = signal_detail_response.json()
    assert signal_detail["paper_performance_summary"]["filled_orders"] >= 1
    assert isinstance(signal_detail["recent_diagnostics"], list)
