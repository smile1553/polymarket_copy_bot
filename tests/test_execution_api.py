from app.core.enums import ExecutionRequestStatus
from app.models.execution import ExecutionRequest
from app.models.paper import PaperPosition
from app.models.trade_signal import TradeSignal


def test_execution_request_api_flow(client, execution_dataset):
    signal = execution_dataset["signal"]
    trader = execution_dataset["trader"]
    market = execution_dataset["market"]
    outcome = execution_dataset["outcome"]

    create_response = client.post(
        "/api/execution/requests",
        json={
            "signal_id_ref": signal.id,
            "execution_mode": "dry_run",
            "requested_action": "place_order",
            "trader_id_ref": trader.id,
            "market_id_ref": market.id,
            "outcome_id_ref": outcome.id,
            "side": "buy",
            "requested_price": 0.61,
            "requested_quantity": 20.0,
        },
    )
    assert create_response.status_code == 201
    request_id = create_response.json()["id"]

    validate_response = client.post(f"/api/execution/requests/{request_id}/validate")
    assert validate_response.status_code == 200
    assert validate_response.json()["valid"] is True

    execute_response = client.post(f"/api/execution/requests/{request_id}/execute")
    assert execute_response.status_code == 200
    payload = execute_response.json()
    assert payload["status"] == "dry_run_completed"
    assert len(payload["audit_logs"]) >= 3

    list_response = client.get(f"/api/execution/requests?status=dry_run_completed&market_id={market.id}")
    assert list_response.status_code == 200
    assert len(list_response.json()) >= 1

    signal_detail_response = client.get(f"/api/signals/{signal.id}")
    assert signal_detail_response.status_code == 200
    detail = signal_detail_response.json()
    assert "direct_paper_positions" in detail
    assert "related_market_positions" in detail
    assert len(detail["related_execution_requests"]) >= 1
    assert len(detail["recent_execution_audit_logs"]) >= 1


def test_connector_stub_api_flow_and_venue_inspection(client, execution_dataset):
    signal = execution_dataset["signal"]
    trader = execution_dataset["trader"]
    market = execution_dataset["market"]
    outcome = execution_dataset["outcome"]

    create_response = client.post(
        "/api/execution/requests",
        json={
            "signal_id_ref": signal.id,
            "execution_mode": "connector_stub",
            "requested_action": "place_order",
            "trader_id_ref": trader.id,
            "market_id_ref": market.id,
            "outcome_id_ref": outcome.id,
            "side": "buy",
            "requested_price": 0.61,
            "requested_quantity": 20.0,
        },
    )
    assert create_response.status_code == 201
    request_id = create_response.json()["id"]

    submit_response = client.post(f"/api/execution/requests/{request_id}/submit-to-stub")
    assert submit_response.status_code == 200
    submitted = submit_response.json()
    assert submitted["status"] == "stub_submitted"
    assert len(submitted["venue_orders"]) == 1
    assert submitted["connector_profile"]["mode"] == "stub"
    assert submitted["active_environment_guardrail"]["environment_name"] == "local"
    venue_order_id = submitted["venue_orders"][0]["id"]

    health_response = client.get("/api/execution/connectors/health")
    assert health_response.status_code == 200
    assert health_response.json()[0]["ok"] is True

    status_response = client.get(f"/api/execution/requests/{request_id}/status")
    assert status_response.status_code == 200
    assert status_response.json()["venue_orders"][0]["status"] == "working"

    venue_orders_response = client.get("/api/execution/venue-orders?venue_name=polymarket_stub")
    assert venue_orders_response.status_code == 200
    assert len(venue_orders_response.json()) >= 1

    venue_order_detail = client.get(f"/api/execution/venue-orders/{venue_order_id}")
    assert venue_order_detail.status_code == 200
    assert len(venue_order_detail.json()["events"]) >= 2

    signal_detail = client.get(f"/api/signals/{signal.id}")
    assert signal_detail.status_code == 200
    payload = signal_detail.json()
    assert len(payload["related_venue_orders"]) >= 1
    assert "venue_order_status_counts" in payload
    assert "latest_venue_order_status" in payload
    assert "latest_venue_status" not in payload
    assert payload["latest_venue_order_status"] in {"accepted", "working", "filled", "cancelled"}


def test_connector_stub_cancel_returns_structured_error_for_terminal_order(client, execution_dataset):
    signal = execution_dataset["signal"]
    trader = execution_dataset["trader"]
    market = execution_dataset["market"]
    outcome = execution_dataset["outcome"]

    create_response = client.post(
        "/api/execution/requests",
        json={
            "signal_id_ref": signal.id,
            "execution_mode": "connector_stub",
            "requested_action": "place_order",
            "trader_id_ref": trader.id,
            "market_id_ref": market.id,
            "outcome_id_ref": outcome.id,
            "side": "buy",
            "requested_price": 0.61,
            "requested_quantity": 20.0,
        },
    )
    request_id = create_response.json()["id"]

    assert client.post(f"/api/execution/requests/{request_id}/submit-to-stub").status_code == 200
    assert client.get(f"/api/execution/requests/{request_id}/status").status_code == 200
    assert client.get(f"/api/execution/requests/{request_id}/status").status_code == 200

    cancel_response = client.post(f"/api/execution/requests/{request_id}/cancel")
    assert cancel_response.status_code == 409
    payload = cancel_response.json()
    assert payload["detail"]["error_type"] == "StubStateTransitionError"


def test_execution_request_validation_rejection_api(client, execution_dataset):
    signal = execution_dataset["signal"]
    trader = execution_dataset["trader"]
    market = execution_dataset["market"]
    outcome = execution_dataset["outcome"]

    signer_list = client.get("/api/execution/signers").json()
    active_id = next(item["id"] for item in signer_list if item["is_active"])
    disable_response = client.patch(f"/api/execution/signers/{active_id}", json={"is_active": False})
    assert disable_response.status_code == 200

    create_response = client.post(
        "/api/execution/requests",
        json={
            "signal_id_ref": signal.id,
            "execution_mode": "dry_run",
            "requested_action": "place_order",
            "trader_id_ref": trader.id,
            "market_id_ref": market.id,
            "outcome_id_ref": outcome.id,
            "side": "buy",
            "requested_price": 0.61,
            "requested_quantity": 20.0,
        },
    )
    request_id = create_response.json()["id"]

    validate_response = client.post(f"/api/execution/requests/{request_id}/validate")
    assert validate_response.status_code == 200
    payload = validate_response.json()
    assert payload["valid"] is False
    assert "signer" in (payload["failure_reason"] or "").lower()


def test_signer_profile_crud_api(client):
    list_response = client.get("/api/execution/signers")
    assert list_response.status_code == 200

    create_response = client.post(
        "/api/execution/signers",
        json={
            "name": "api-mock-signer",
            "mode": "mock",
            "is_active": True,
            "description": "Created from API test",
        },
    )
    assert create_response.status_code == 201
    signer = create_response.json()
    assert signer["mode"] == "mock"
    assert signer["is_active"] is True

    update_response = client.patch(
        f"/api/execution/signers/{signer['id']}",
        json={"description": "Updated signer", "is_active": False},
    )
    assert update_response.status_code == 200
    updated = update_response.json()
    assert updated["description"] == "Updated signer"
    assert updated["is_active"] is False


def test_connector_guardrail_and_readiness_api(client, execution_dataset):
    connectors = client.get("/api/execution/connectors")
    assert connectors.status_code == 200
    assert len(connectors.json()) >= 1
    connector_id = connectors.json()[0]["id"]

    readiness_run = client.post(f"/api/execution/connectors/{connector_id}/readiness/run")
    assert readiness_run.status_code == 201
    assert readiness_run.json()["status"] == "pass"

    readiness_get = client.get(f"/api/execution/connectors/{connector_id}/readiness")
    assert readiness_get.status_code == 200

    guardrails = client.get("/api/execution/guardrails")
    assert guardrails.status_code == 200
    assert guardrails.json()[0]["environment_name"] == "local"

    reports = client.get("/api/execution/readiness-reports?status=pass")
    assert reports.status_code == 200
    assert len(reports.json()) >= 1


def test_future_live_connector_rejected_by_api(client, execution_dataset):
    response = client.post(
        "/api/execution/connectors",
        json={
            "name": "api-future-live",
            "venue_name": "polymarket_stub",
            "mode": "future_live",
            "is_enabled": False,
            "is_default": False,
            "actor": "tester",
        },
    )
    assert response.status_code == 409
    assert "future_live" in response.json()["detail"]["message"]


def test_config_audit_logs_api(client, execution_dataset):
    create_response = client.post(
        "/api/execution/connectors",
        json={
            "name": "api-disabled-profile",
            "venue_name": "polymarket_stub",
            "mode": "disabled",
            "is_enabled": False,
            "is_default": False,
            "actor": "tester",
        },
    )
    assert create_response.status_code == 201

    audit_logs = client.get("/api/execution/config-audit-logs?config_type=connector_profile")
    assert audit_logs.status_code == 200
    assert len(audit_logs.json()) >= 1


def test_signal_detail_separates_direct_and_context_positions(client, db_session, paper_dataset):
    signal = paper_dataset["signal"]
    market = paper_dataset["market"]
    outcome = paper_dataset["outcome"]

    db_session.add(
        PaperPosition(
            market_id_ref=market.id,
            outcome_id_ref=outcome.id,
            side="buy",
            quantity=15.0,
            avg_entry_price=0.60,
            realized_pnl=0.0,
            unrealized_pnl=0.2,
            status="open",
            opened_at=signal.generated_at,
        )
    )
    db_session.commit()

    response = client.get(f"/api/signals/{signal.id}")
    assert response.status_code == 200
    payload = response.json()
    assert payload["direct_paper_positions"] == []
    assert len(payload["related_market_positions"]) == 1


def test_signal_detail_venue_status_summary_handles_mixed_outcomes(client, db_session, execution_dataset):
    signal = execution_dataset["signal"]
    trader = execution_dataset["trader"]
    market = execution_dataset["market"]
    outcome = execution_dataset["outcome"]

    first = client.post(
        "/api/execution/requests",
        json={
            "signal_id_ref": signal.id,
            "execution_mode": "connector_stub",
            "requested_action": "place_order",
            "trader_id_ref": trader.id,
            "market_id_ref": market.id,
            "outcome_id_ref": outcome.id,
            "side": "buy",
            "requested_price": 0.61,
            "requested_quantity": 20.0,
        },
    ).json()
    second = client.post(
        "/api/execution/requests",
        json={
            "signal_id_ref": signal.id,
            "execution_mode": "connector_stub",
            "requested_action": "place_order",
            "trader_id_ref": trader.id,
            "market_id_ref": market.id,
            "outcome_id_ref": outcome.id,
            "side": "buy",
            "requested_price": 0.61,
            "requested_quantity": 10.0,
        },
    ).json()

    client.post(f"/api/execution/requests/{first['id']}/submit-to-stub")
    client.get(f"/api/execution/requests/{first['id']}/status")
    client.get(f"/api/execution/requests/{first['id']}/status")

    client.post(f"/api/execution/requests/{second['id']}/submit-to-stub")
    client.post(f"/api/execution/requests/{second['id']}/cancel")

    detail = client.get(f"/api/signals/{signal.id}").json()
    assert detail["venue_order_status_counts"]["filled"] >= 1
    assert detail["venue_order_status_counts"]["cancelled"] >= 1


def test_paper_order_detail_uses_associated_execution_request_naming(client, db_session, execution_dataset):
    signal = execution_dataset["signal"]
    trader = execution_dataset["trader"]
    market = execution_dataset["market"]
    outcome = execution_dataset["outcome"]

    approval_response = client.post(
        f"/api/signals/{signal.id}/approve",
        json={"actor": "ops@example.local", "reason": "Approve for paper execution"},
    )
    order_id = approval_response.json()["paper_order"]["id"]

    other_signal = TradeSignal(
        trader_id=trader.id,
        market_id=market.id,
        source_trade_id=signal.source_trade_id,
        direction="follow",
        confidence=0.55,
        rationale="secondary signal for association semantics",
        status="approved",
        execution_ready=False,
        source_trade_time=signal.source_trade_time,
        signal_generated_time=signal.signal_generated_time,
        delay_ms=signal.delay_ms,
        generated_at=signal.generated_at,
    )
    db_session.add(other_signal)
    db_session.flush()
    db_session.add(
        ExecutionRequest(
            signal_id_ref=other_signal.id,
            paper_order_id_ref=order_id,
            execution_mode="dry_run",
            requested_action="place_order",
            trader_id_ref=trader.id,
            market_id_ref=market.id,
            outcome_id_ref=outcome.id,
            side="buy",
            requested_price=0.61,
            requested_quantity=5.0,
            status=ExecutionRequestStatus.PENDING,
        )
    )
    db_session.commit()

    detail = client.get(f"/api/paper/orders/{order_id}")
    assert detail.status_code == 200
    payload = detail.json()
    assert "associated_execution_requests" in payload
    assert "related_execution_requests" not in payload
    assert "latest_venue_order_status" in payload
    assert "latest_venue_status" not in payload
    assert any(item["signal_id_ref"] != signal.id for item in payload["associated_execution_requests"])
    assert all(item["relationship_type"] == "shared_paper_order_reference" for item in payload["associated_execution_requests"])
