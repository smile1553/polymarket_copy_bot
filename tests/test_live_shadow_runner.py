from datetime import timedelta

import pytest

from app.core.config import get_settings
from app.models.shadow_runner import ShadowRunnerState
from app.services.live_shadow_runner import LiveShadowRunnerService


def test_live_shadow_runner_single_cycle_success(db_session, shadow_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "polymarket_ingestion_enabled", True)

    def fake_sync_all(self):
        return {"markets": 1, "trades": 0, "positions": 0, "wallets": 1}

    monkeypatch.setattr("app.integrations.polymarket.ingestion_service.PolymarketIngestionService.sync_all", fake_sync_all)

    result = LiveShadowRunnerService(db_session).run_cycle()

    assert result.state.status == "idle"
    assert result.cycle.status == "completed"
    assert result.cycle.ingestion_summary_json is not None
    assert result.cycle.shadow_summary_json is not None


def test_live_shadow_runner_prevents_overlap(db_session, shadow_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "polymarket_ingestion_enabled", True)
    service = LiveShadowRunnerService(db_session)
    state = db_session.query(ShadowRunnerState).filter_by(runner_name=service.DEFAULT_RUNNER_NAME).first() or service._state(service.DEFAULT_RUNNER_NAME)
    state.status = "running"
    state.current_cycle_started_at = shadow_dataset["trade"].executed_at
    db_session.add(state)
    db_session.commit()

    with pytest.raises(RuntimeError):
        service.run_cycle()


def test_live_shadow_runner_handles_ingestion_failure(db_session, shadow_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "polymarket_ingestion_enabled", True)

    def failing_sync_all(self):
        raise RuntimeError("fixture ingestion failed")

    monkeypatch.setattr("app.integrations.polymarket.ingestion_service.PolymarketIngestionService.sync_all", failing_sync_all)
    service = LiveShadowRunnerService(db_session)

    with pytest.raises(RuntimeError):
        service.run_cycle()

    status = service.get_state()
    assert status.state.status == "error"
    assert "fixture ingestion failed" in (status.state.last_error_message or "")
