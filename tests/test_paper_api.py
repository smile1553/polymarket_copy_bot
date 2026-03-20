def test_paper_api_endpoints(client, paper_dataset):
    signal = paper_dataset["signal"]
    trader = paper_dataset["trader"]
    market = paper_dataset["market"]

    approve_response = client.post(
        f"/api/signals/{signal.id}/approve",
        json={"actor": "ops@example.local", "reason": "Approved in paper API test"},
    )
    assert approve_response.status_code == 200
    payload = approve_response.json()
    order_id = payload["paper_order"]["id"]
    position_id = payload["paper_position"]["id"]

    orders_response = client.get(f"/api/paper/orders?trader_id={trader.id}&market_id={market.id}")
    assert orders_response.status_code == 200
    orders = orders_response.json()
    assert len(orders) == 1
    assert orders[0]["id"] == order_id

    order_detail_response = client.get(f"/api/paper/orders/{order_id}")
    assert order_detail_response.status_code == 200
    assert order_detail_response.json()["status"] == "filled"

    positions_response = client.get(f"/api/paper/positions?market_id={market.id}")
    assert positions_response.status_code == 200
    positions = positions_response.json()
    assert len(positions) == 1
    assert positions[0]["id"] == position_id

    position_detail_response = client.get(f"/api/paper/positions/{position_id}")
    assert position_detail_response.status_code == 200
    assert position_detail_response.json()["status"] == "open"

    summary_response = client.get("/api/paper/positions/summary")
    assert summary_response.status_code == 200
    summary = summary_response.json()
    assert summary["open_positions"] == 1

    approvals_response = client.get(f"/api/approvals?trader_id={trader.id}&market_id={market.id}")
    assert approvals_response.status_code == 200
    approvals = approvals_response.json()
    assert len(approvals) >= 1
    assert approvals[0]["decision_type"] in {"approved", "auto_skipped"}
