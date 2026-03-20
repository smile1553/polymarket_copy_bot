from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models.paper import PaperOrder, PaperPosition
from app.models.risk import RiskEvent
from app.models.trade_signal import TradeSignal
from app.models.trader import TraderTrade
from app.services.control_service import ControlService
from app.services.paper_execution_service import PaperExecutionService


def test_paper_execution_creates_order_fill_and_position(db_session, paper_dataset):
    signal = paper_dataset["signal"]
    outcome = paper_dataset["outcome"]

    result = PaperExecutionService(db_session).execute_approved_signal(signal, actor="tester")

    assert result.risk_passed is True
    assert result.workflow_status == "paper_executed"
    assert result.paper_order is not None
    assert result.paper_fill is not None
    assert result.paper_position is not None
    assert result.paper_order.status == "filled"
    assert result.paper_position.quantity == 60.0

    expected_unrealized = round((outcome.price - result.paper_position.avg_entry_price) * 60.0, 6)
    assert round(result.paper_position.unrealized_pnl, 6) == expected_unrealized


def test_position_updates_when_multiple_same_side_paper_executions(db_session, paper_dataset):
    service = PaperExecutionService(db_session)
    signal = paper_dataset["signal"]
    trader = paper_dataset["trader"]
    market = paper_dataset["market"]

    first = service.execute_approved_signal(signal, actor="tester")
    assert first.paper_position is not None

    next_trade_time = datetime.now(UTC) - timedelta(minutes=5)
    second_trade = TraderTrade(
        trader_id=trader.id,
        market_id=market.id,
        side="buy",
        outcome_name="Yes",
        quantity=30.0,
        price=0.6,
        notional_value=18.0,
        fee_amount=0.05,
        realized_pnl=None,
        external_trade_id="paper-trade-002",
        executed_at=next_trade_time,
        raw_payload='{"fixture":"paper-repeat"}',
    )
    db_session.add(second_trade)
    db_session.flush()

    second_signal = TradeSignal(
        trader_id=trader.id,
        market_id=market.id,
        source_trade_id=second_trade.id,
        direction="follow",
        confidence=0.8,
        rationale="Second signal to update position.",
        status="approved",
        execution_ready=False,
        source_trade_time=next_trade_time,
        signal_generated_time=next_trade_time + timedelta(milliseconds=500),
        delay_ms=500,
        generated_at=next_trade_time + timedelta(milliseconds=500),
    )
    db_session.add(second_signal)
    db_session.commit()

    second = service.execute_approved_signal(second_signal, actor="tester")
    assert second.paper_position is not None

    positions = list(db_session.scalars(select(PaperPosition)).all())
    assert len(positions) == 1
    assert round(positions[0].quantity, 6) == 90.0
    assert positions[0].avg_entry_price > 0.0


def test_risk_gate_blocks_when_emergency_stop_active(db_session, paper_dataset):
    signal = paper_dataset["signal"]
    ControlService(db_session).emergency_stop()

    result = PaperExecutionService(db_session).execute_approved_signal(signal, actor="risk-tester")

    assert result.risk_passed is False
    assert result.paper_order is None
    assert "emergency stop" in result.message.lower()
    assert db_session.scalar(select(PaperOrder).where(PaperOrder.signal_id_ref == signal.id)) is None
    assert db_session.scalar(select(RiskEvent).where(RiskEvent.event_type == "paper_execution_blocked")) is not None
