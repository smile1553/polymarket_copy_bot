from app.core.config import get_settings
from app.services.shadow_trading_service import ShadowTradingService


def test_ui_pages_render_with_sparse_state(client):
    for path in ["/ui", "/ui/runner", "/ui/account", "/ui/traders", "/ui/config", "/ui/evaluation"]:
        response = client.get(path)
        assert response.status_code == 200
        assert "Polycopy Control Panel" in response.text


def test_ui_pages_render_with_shadow_data(client, shadow_dataset):
    ShadowTradingService(shadow_dataset["service"].db).process_trade(shadow_dataset["trade"])

    dashboard = client.get("/ui")
    assert dashboard.status_code == 200
    assert "legacy positions" in dashboard.text

    account = client.get("/ui/account")
    assert account.status_code == 200
    assert "Account Summary" in account.text

    traders = client.get("/ui/traders")
    assert traders.status_code == 200
    assert "Trader Selection" in traders.text


def test_ui_runner_run_once_action(client, db_session, shadow_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "polymarket_ingestion_enabled", True)

    def fake_sync_all(self):
        return {"markets": 1, "trades": 0, "positions": 0, "wallets": 1}

    monkeypatch.setattr("app.integrations.polymarket.ingestion_service.PolymarketIngestionService.sync_all", fake_sync_all)
    monkeypatch.setattr("app.ui.routes.shadow_scheduler.session_factory", lambda: db_session)

    response = client.post("/ui/runner/action/run-once", follow_redirects=True)
    assert response.status_code == 200
    assert "已手動跑完一輪" in response.text


def test_ui_config_form_updates_copytrade_config(client, shadow_dataset):
    response = client.post(
        "/ui/config/copytrade",
        data={"payload": '{\n  "fixed_order_amount": 65.0\n}'},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "設定已更新" in response.text

    config_page = client.get("/ui/config")
    assert config_page.status_code == 200
    assert "65.0" in config_page.text
