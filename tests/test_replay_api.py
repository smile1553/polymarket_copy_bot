from datetime import timedelta

from app.schemas.shadow import ReplayRunCreateRequest
from app.services.replay_service import ReplayService


def test_replay_api_endpoints(client, shadow_dataset):
    trade = shadow_dataset["trade"]
    response = client.post(
        "/api/shadow/replay/run",
        json={
            "from_time": (trade.executed_at - timedelta(minutes=1)).isoformat(),
            "to_time": (trade.executed_at + timedelta(minutes=1)).isoformat(),
            "trader_ids": [trade.trader_id],
            "reset_virtual_account_before_run": True,
            "run_name": "api-replay",
        },
    )
    assert response.status_code == 201
    payload = response.json()
    run_id = payload["id"]
    assert payload["status"] == "completed"

    runs = client.get("/api/shadow/replay/runs")
    assert runs.status_code == 200
    assert any(item["id"] == run_id for item in runs.json())

    detail = client.get(f"/api/shadow/replay/runs/{run_id}")
    assert detail.status_code == 200
    assert detail.json()["id"] == run_id

    events = client.get(f"/api/shadow/replay/runs/{run_id}/events")
    assert events.status_code == 200
    assert len(events.json()) >= 1

    results = client.get(f"/api/shadow/replay/runs/{run_id}/results")
    assert results.status_code == 200
    assert "final_equity" in results.json()
