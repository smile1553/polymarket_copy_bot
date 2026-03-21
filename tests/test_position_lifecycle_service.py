from datetime import UTC, datetime, timedelta

from app.models.paper import PaperPosition
from app.models.position_lifecycle import PositionExitEvent, PositionLifecycleState
from app.models.trader_selection import TraderSelectionState
from app.services.exit_policy_service import ExitPolicyService
from app.services.position_lifecycle_service import PositionLifecycleService
from app.services.shadow_trading_service import ShadowTradingService


def test_position_transitions_to_legacy_when_trader_leaves_active_follow_set(db_session, shadow_dataset):
    service = ShadowTradingService(db_session)
    trade = shadow_dataset["trade"]

    assert service.process_trade(trade) is True

    state = db_session.query(TraderSelectionState).filter(TraderSelectionState.trader_id_ref == trade.trader_id).one()
    state.state = "watchlist"
    db_session.add(state)
    db_session.commit()

    summary = PositionLifecycleService(db_session).sync_lifecycle_states(datetime.now(UTC))
    lifecycle = db_session.query(PositionLifecycleState).one()

    assert summary["transitioned_to_legacy"] == 1
    assert lifecycle.lifecycle_state == "legacy"
    assert lifecycle.close_policy_reason == "trader_rotated_out"
    assert db_session.query(PositionExitEvent).filter(PositionExitEvent.paper_position_id_ref == lifecycle.paper_position_id_ref).count() >= 1


def test_legacy_position_does_not_receive_additive_follow_actions(db_session, shadow_dataset):
    service = ShadowTradingService(db_session)
    trade = shadow_dataset["trade"]
    assert service.process_trade(trade) is True

    state = db_session.query(TraderSelectionState).filter(TraderSelectionState.trader_id_ref == trade.trader_id).one()
    state.state = "watchlist"
    db_session.add(state)
    db_session.commit()
    PositionLifecycleService(db_session).sync_lifecycle_states(datetime.now(UTC))

    state.state = "active"
    db_session.add(state)
    db_session.commit()

    decision = service.evaluate_trade(trade)
    assert decision.eligible is False
    assert "legacy position" in decision.reason


def test_timed_exit_policy_closes_legacy_position_in_paper_mode(db_session, shadow_dataset):
    service = ShadowTradingService(db_session)
    trade = shadow_dataset["trade"]
    assert service.process_trade(trade) is True

    selection_state = db_session.query(TraderSelectionState).filter(TraderSelectionState.trader_id_ref == trade.trader_id).one()
    selection_state.state = "watchlist"
    db_session.add(selection_state)
    db_session.commit()

    lifecycle_service = PositionLifecycleService(db_session)
    lifecycle_service.sync_lifecycle_states(datetime.now(UTC))
    lifecycle = db_session.query(PositionLifecycleState).one()
    lifecycle.became_legacy_at = datetime.now(UTC) - timedelta(hours=2)
    db_session.add(lifecycle)

    policy = lifecycle_service._active_policy()
    policy.legacy_exit_mode = "timed_exit"
    policy.timed_exit_hours = 1
    db_session.add(policy)
    db_session.commit()

    summary = ExitPolicyService(db_session).evaluate(datetime.now(UTC))

    db_session.refresh(lifecycle)
    position = db_session.get(PaperPosition, lifecycle.paper_position_id_ref)
    events = db_session.query(PositionExitEvent).filter(PositionExitEvent.paper_position_id_ref == lifecycle.paper_position_id_ref).all()

    assert summary.closed_count == 1
    assert lifecycle.lifecycle_state == "closed"
    assert position.status == "closed"
    assert any(event.event_type == "shadow_closed" for event in events)
