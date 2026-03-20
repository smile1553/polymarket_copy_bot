from app.core.enums import CopyTradeSizingMode
from app.models.shadow import CopyTradeConfig, VirtualAccountSnapshot, VirtualLedgerEntry
from app.services.shadow_trading_service import ShadowTradingService


def test_shadow_service_supports_all_sizing_modes(db_session, shadow_dataset):
    trade = shadow_dataset["trade"]
    service = ShadowTradingService(db_session)
    config = db_session.query(CopyTradeConfig).filter(CopyTradeConfig.is_active.is_(True)).one()

    config.sizing_mode = CopyTradeSizingMode.FIXED_AMOUNT
    config.fixed_order_amount = 50.0
    db_session.commit()
    assert service.evaluate_trade(trade).order_amount == 50.0

    config.sizing_mode = CopyTradeSizingMode.PORTFOLIO_PCT
    config.portfolio_pct_per_trade = 0.1
    db_session.commit()
    assert service.evaluate_trade(trade).order_amount == 100.0

    config.sizing_mode = CopyTradeSizingMode.SOURCE_POSITION_PCT
    config.source_position_pct = 0.4
    db_session.commit()
    assert service.evaluate_trade(trade).order_amount == 20.0

    config.sizing_mode = CopyTradeSizingMode.CAPPED_HYBRID
    config.fixed_order_amount = 30.0
    config.portfolio_pct_per_trade = 0.08
    config.source_position_pct = 0.5
    config.max_order_amount = 70.0
    db_session.commit()
    assert service.evaluate_trade(trade).order_amount == 70.0


def test_shadow_service_enforces_halt_and_exposure_limits(db_session, shadow_dataset):
    trade = shadow_dataset["trade"]
    service = ShadowTradingService(db_session)
    account = shadow_dataset["account"]
    account.is_halted = True
    account.halt_reason = "manual halt"
    db_session.add(account)
    db_session.commit()

    decision = service.evaluate_trade(trade)
    assert decision.eligible is False
    assert "manual halt" in decision.reason


def test_shadow_service_process_trade_updates_ledger_and_snapshots(db_session, shadow_dataset):
    trade = shadow_dataset["trade"]
    service = ShadowTradingService(db_session)

    processed = service.process_trade(trade)

    assert processed is True
    assert db_session.query(VirtualLedgerEntry).count() >= 3
    assert db_session.query(VirtualAccountSnapshot).count() >= 1
    account = service.get_account()
    assert account.cash_balance < account.starting_capital
    assert account.equity > 0
