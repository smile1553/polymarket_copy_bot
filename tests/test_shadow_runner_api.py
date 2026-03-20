from app.core.config import get_settings
from app.services.live_shadow_runner import LiveShadowRunnerService


def test_shadow_runner_status_and_run_once_endpoints(client, db_session, shadow_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "polymarket_ingestion_enabled", True)

    def fake_sync_all(self):
        return {"markets": 1, "trades": 0, "positions": 0, "wallets": 1}

    monkeypatch.setattr("app.integrations.polymarket.ingestion_service.PolymarketIngestionService.sync_all", fake_sync_all)
    monkeypatch.setattr("app.api.routes.shadow.shadow_scheduler.session_factory", lambda: db_session)

    status_response = client.get("/api/shadow/runner/status")
    assert status_response.status_code == 200
    assert status_response.json()["state"]["runner_name"] == "default-live-shadow-runner"

    started = client.post("/api/shadow/runner/start")
    assert started.status_code == 200

    run_once = client.post("/api/shadow/runner/run-once")
    assert run_once.status_code == 200
    assert run_once.json()["state"]["status"] == "idle"

    cycles = client.get("/api/shadow/runner/cycles")
    assert cycles.status_code == 200
    assert len(cycles.json()) >= 1
    cycle_id = cycles.json()[0]["id"]

    cycle_detail = client.get(f"/api/shadow/runner/cycles/{cycle_id}")
    assert cycle_detail.status_code == 200

    events = client.get("/api/shadow/runner/events")
    assert events.status_code == 200
    assert len(events.json()) >= 1


def test_shadow_runner_pause_resume_endpoints(client, db_session, shadow_dataset, monkeypatch):
    monkeypatch.setattr("app.api.routes.shadow.shadow_scheduler.session_factory", lambda: db_session)

    paused = client.post("/api/shadow/runner/pause")
    assert paused.status_code == 200
    assert paused.json()["state"]["status"] == "paused"

    resumed = client.post("/api/shadow/runner/resume")
    assert resumed.status_code == 200
    assert resumed.json()["state"]["status"] in {"idle", "running"}
