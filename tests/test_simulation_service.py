from datetime import UTC, datetime, timedelta

from app.core.enums import SimulationMode, SimulationTradeStatus
from app.models.market import Market, MarketOutcome
from app.models.trade_signal import TradeSignal
from app.models.trader import Trader, TraderTrade
from app.services.simulation_service import SimulationService


def test_simulate_signal_fixed_latency(db_session, simulation_dataset):
    service = SimulationService(db_session)
    signal = simulation_dataset["signal"]

    result = service.simulate_signal(
        signal=signal,
        simulation_run=None,
        mode=SimulationMode.FIXED_LATENCY,
        fixed_latency_ms=1200,
        default_slippage_bps=35,
    )
    db_session.commit()

    assert result.status == SimulationTradeStatus.EXITED
    assert result.latency_ms == 1200
    assert result.signal_id_ref == signal.id
    assert result.entry_price is not None
    assert result.entry_price > result.source_price
    assert result.pnl is not None
    assert result.simulated_entry_time == signal.signal_generated_time + timedelta(milliseconds=1200)


def test_simulate_signal_marks_invalid_when_outcome_pricing_missing(db_session):
    trader = Trader(wallet_address="0xinvalid", display_name="Invalid Trader")
    market = Market(
        polymarket_market_id="pmkt-invalid-001",
        slug="invalid-market",
        question="Invalid market?",
        status="active",
    )
    db_session.add_all([trader, market])
    db_session.flush()

    db_session.add(MarketOutcome(market_id=market.id, outcome_name="Yes", price=None, probability=None))
    db_session.flush()

    source_trade = TraderTrade(
        trader_id=trader.id,
        market_id=market.id,
        side="buy",
        outcome_name="Yes",
        quantity=10.0,
        price=0.5,
        notional_value=5.0,
        fee_amount=0.0,
        realized_pnl=None,
        external_trade_id="invalid-trade-001",
        executed_at=datetime.now(UTC) - timedelta(minutes=20),
        raw_payload='{"fixture":"invalid"}',
    )
    db_session.add(source_trade)
    db_session.flush()

    signal = TradeSignal(
        trader_id=trader.id,
        market_id=market.id,
        source_trade_id=source_trade.id,
        direction="follow",
        confidence=0.6,
        rationale="Missing outcome price should invalidate.",
        status="active",
        execution_ready=False,
        source_trade_time=source_trade.executed_at,
        signal_generated_time=source_trade.executed_at,
        delay_ms=200,
    )
    db_session.add(signal)
    db_session.commit()

    result = SimulationService(db_session).simulate_signal(
        signal=signal,
        simulation_run=None,
        mode=SimulationMode.FIXED_LATENCY,
        fixed_latency_ms=200,
        default_slippage_bps=20,
    )
    db_session.commit()

    assert result.status == SimulationTradeStatus.INVALID
    assert "Missing outcome pricing" in (result.notes or "")
