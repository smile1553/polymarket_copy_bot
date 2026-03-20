def test_signal_approval_flow(client, paper_dataset):
    signal = paper_dataset["signal"]

    response = client.post(
        f"/api/signals/{signal.id}/approve",
        json={"actor": "ops@example.local", "reason": "Approved for paper trading"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["workflow_status"] == "paper_executed"
    assert payload["risk_passed"] is True
    assert payload["paper_order"] is not None
    assert payload["paper_fill"] is not None
    assert payload["paper_position"] is not None

    detail_response = client.get(f"/api/signals/{signal.id}")
    assert detail_response.status_code == 200
    detail = detail_response.json()
    assert detail["workflow_status"] == "paper_executed"
    assert len(detail["approval_history"]) >= 1
    assert len(detail["related_paper_orders"]) == 1


def test_signal_rejection_flow(client, paper_dataset):
    signal = paper_dataset["signal"]

    response = client.post(
        f"/api/signals/{signal.id}/reject",
        json={"actor": "ops@example.local", "reason": "Rejected for paper trading"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["workflow_status"] == "rejected"
    assert payload["paper_order"] is None

    detail_response = client.get(f"/api/signals/{signal.id}")
    assert detail_response.status_code == 200
    detail = detail_response.json()
    assert detail["workflow_status"] == "rejected"
    assert detail["approval_history"][0]["decision_type"] == "rejected"
