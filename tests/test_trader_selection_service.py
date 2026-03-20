from datetime import UTC, datetime, timedelta

from app.models.shadow import VirtualAccount
from app.models.trader import Trader, TraderSnapshot, TraderTrade
from app.models.trader_selection import TraderRotationEvent, TraderSelectionState
from app.schemas.shadow import TraderSelectionProfileUpdateRequest
from app.services.shadow_trading_service import ShadowTradingService
from app.services.trader_selection_service import TraderSelectionService


def test_trader_selection_service_scores_and_limits_top_n_active(db_session, shadow_dataset):
    now = datetime.now(UTC)
    trader = Trader(
        wallet_address="0xwatch",
        display_name="Watch Trader",
        score=61.0,
        total_volume=900.0,
        win_rate=0.52,
        tracking_enabled=True,
        last_trade_at=now - timedelta(hours=1),
    )
    db_session.add(trader)
    db_session.flush()
    db_session.add(
        TraderSnapshot(
            trader_id=trader.id,
            realized_pnl=3.0,
            unrealized_pnl=0.0,
            win_rate=0.52,
            average_position_size=30.0,
            open_positions=0,
            score=61.0,
            roi_7d=0.02,
            roi_30d=0.04,
            win_rate_7d=0.5,
            win_rate_30d=0.52,
            recent_trade_count=5,
            score_decay_factor=0.97,
            last_trade_at=now - timedelta(hours=1),
        )
    )
    db_session.add(
        TraderTrade(
            trader_id=trader.id,
            market_id=shadow_dataset["market"].id,
            side="buy",
            outcome_name="Yes",
            quantity=20.0,
            price=0.55,
            notional_value=11.0,
            fee_amount=0.0,
            realized_pnl=0.5,
            external_trade_id="watch-trade-001",
            executed_at=now - timedelta(hours=1),
            raw_payload='{"fixture":"selection"}',
        )
    )
    db_session.commit()

    service = TraderSelectionService(db_session)
    service.update_profile(TraderSelectionProfileUpdateRequest(max_active_traders=1))
    result = service.evaluate_all()

    assert result.active_count == 1
    assert shadow_dataset["trader"].id in result.active_trader_ids
    other_state = service.get_state(trader.id)
    assert other_state is not None
    assert other_state.state == "watchlist"


def test_trader_selection_service_stale_trader_downgrades_and_records_event(db_session, shadow_dataset):
    service = TraderSelectionService(db_session)
    snapshot = db_session.query(TraderSnapshot).filter(TraderSnapshot.trader_id == shadow_dataset["trader"].id).one()
    snapshot.last_trade_at = datetime.now(UTC) - timedelta(days=10)
    db_session.add(snapshot)
    db_session.commit()

    service.evaluate_all()

    state = service.get_state(shadow_dataset["trader"].id)
    assert state is not None
    assert state.state == "disabled"
    assert db_session.query(TraderRotationEvent).count() >= 1


def test_trader_selection_service_rotation_cooldown_prevents_thrash(db_session, shadow_dataset):
    service = TraderSelectionService(db_session)
    service.evaluate_all()
    state_before = db_session.query(TraderSelectionState).filter(TraderSelectionState.trader_id_ref == shadow_dataset["trader"].id).one()
    assert state_before.state == "active"

    snapshot = db_session.query(TraderSnapshot).filter(TraderSnapshot.trader_id == shadow_dataset["trader"].id).one()
    snapshot.win_rate_7d = 0.2
    snapshot.roi_7d = -0.02
    db_session.add(snapshot)
    db_session.commit()

    service.evaluate_all()

    state_after = db_session.query(TraderSelectionState).filter(TraderSelectionState.trader_id_ref == shadow_dataset["trader"].id).one()
    assert state_after.state == "active"
    assert "cooldown" in (state_after.selection_reason or "")


def test_shadow_trading_respects_active_only_follow_states(db_session, shadow_dataset):
    service = TraderSelectionService(db_session)
    service.evaluate_all()
    state = db_session.query(TraderSelectionState).filter(TraderSelectionState.trader_id_ref == shadow_dataset["trader"].id).one()
    state.state = "watchlist"
    db_session.add(state)
    db_session.commit()

    decision = ShadowTradingService(db_session).evaluate_trade(shadow_dataset["trade"])

    assert decision.eligible is False
    assert "watchlist" in decision.reason
