def test_run_simulation_and_query_results(client, db_session, simulation_dataset):
    signal = simulation_dataset["signal"]
    trader = simulation_dataset["trader"]
    market = simulation_dataset["market"]

    run_response = client.post(
        "/api/simulation/run",
        json={
            "name": "API Fixed Latency Run",
            "description": "Run from API test",
            "mode": "fixed_latency",
            "fixed_latency_ms": 900,
            "default_slippage_bps": 30,
            "signal_ids": [signal.id],
        },
    )

    assert run_response.status_code == 201
    payload = run_response.json()
    assert payload["run"]["status"] == "completed"
    assert len(payload["results"]) == 1
    result_id = payload["results"][0]["id"]
    run_id = payload["run"]["id"]

    results_response = client.get(f"/api/simulation/results?trader_id={trader.id}&simulation_run_id={run_id}")
    assert results_response.status_code == 200
    results = results_response.json()
    assert len(results) == 1
    assert results[0]["market_id_ref"] == market.id

    detail_response = client.get(f"/api/simulation/results/{result_id}")
    assert detail_response.status_code == 200
    assert detail_response.json()["id"] == result_id


def test_trader_simulation_summary_and_signal_detail_enrichment(client, simulation_dataset):
    signal = simulation_dataset["signal"]
    trader = simulation_dataset["trader"]

    client.post(
        "/api/simulation/run",
        json={
            "name": "Signal Detail Enrichment",
            "mode": "fixed_latency",
            "fixed_latency_ms": 1100,
            "default_slippage_bps": 35,
            "signal_ids": [signal.id],
        },
    )

    summary_response = client.get(f"/api/simulation/trader/{trader.id}")
    assert summary_response.status_code == 200
    summary = summary_response.json()
    assert summary["trader_id"] == trader.id
    assert summary["total_simulated_trades"] == 1

    signal_response = client.get(f"/api/signals/{signal.id}")
    assert signal_response.status_code == 200
    detail = signal_response.json()
    assert detail["id"] == signal.id
    assert detail["delay_ms"] == 1100
    assert len(detail["related_simulations"]) == 1


def test_simulation_invalid_result_when_market_data_insufficient(client, db_session, simulation_dataset):
    outcome = simulation_dataset["outcome"]
    signal = simulation_dataset["signal"]
    outcome.price = None
    db_session.add(outcome)
    db_session.commit()

    run_response = client.post(
        "/api/simulation/run",
        json={
            "name": "Insufficient Data Run",
            "mode": "fixed_latency",
            "fixed_latency_ms": 500,
            "default_slippage_bps": 25,
            "signal_ids": [signal.id],
        },
    )

    assert run_response.status_code == 201
    result = run_response.json()["results"][0]
    assert result["status"] == "invalid"
    assert result["entry_price"] is None
