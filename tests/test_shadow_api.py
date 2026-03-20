from app.core.config import get_settings
from app.services.trader_selection_service import TraderSelectionService


def test_shadow_account_and_config_endpoints(client, shadow_dataset):
    account_response = client.get("/api/shadow/account")
    assert account_response.status_code == 200
    assert account_response.json()["name"]

    config_response = client.get("/api/shadow/config")
    assert config_response.status_code == 200
    payload = config_response.json()
    assert payload["portfolio"]["is_active"] is True
    assert payload["risk"]["is_active"] is True
    assert payload["copytrade"]["is_active"] is True


def test_shadow_config_patch_and_recent_views(client, shadow_dataset):
    patch_response = client.patch("/api/shadow/config/copytrade", json={"fixed_order_amount": 65.0})
    assert patch_response.status_code == 200
    assert patch_response.json()["fixed_order_amount"] == 65.0

    service = shadow_dataset["service"]
    service.process_trade(shadow_dataset["trade"])

    overview = client.get("/api/self/overview")
    assert overview.status_code == 200
    assert overview.json()["virtual_account"] is not None

    recent = client.get("/api/self/recent")
    assert recent.status_code == 200
    assert any(item["source"] == "shadow" for item in recent.json()["items"])


def test_shadow_sync_run_rejects_when_ingestion_disabled(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "polymarket_ingestion_enabled", False)
    response = client.post("/api/shadow/sync/run")
    assert response.status_code == 409


def test_shadow_selection_endpoints(client, db_session, shadow_dataset):
    TraderSelectionService(db_session).evaluate_all()

    profile = client.get("/api/shadow/selection/profile")
    assert profile.status_code == 200
    assert profile.json()["is_active"] is True

    patch_profile = client.patch("/api/shadow/selection/profile", json={"max_active_traders": 1})
    assert patch_profile.status_code == 200
    assert patch_profile.json()["max_active_traders"] == 1

    states = client.get("/api/shadow/selection/states")
    assert states.status_code == 200
    assert len(states.json()) >= 1

    trader_id = shadow_dataset["trader"].id
    state_detail = client.get(f"/api/shadow/selection/states/{trader_id}")
    assert state_detail.status_code == 200
    assert state_detail.json()["trader"]["id"] == trader_id

    events = client.get("/api/shadow/selection/events")
    assert events.status_code == 200
    assert len(events.json()) >= 1

    evaluation = client.post("/api/shadow/selection/evaluate")
    assert evaluation.status_code == 200
    assert "active_count" in evaluation.json()
