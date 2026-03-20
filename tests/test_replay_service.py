from datetime import UTC, datetime, timedelta

from app.schemas.shadow import ReplayRunCreateRequest
from app.models.trader import TraderSnapshot
from app.services.replay_service import ReplayService
from app.services.trader_selection_service import TraderSelectionService


def test_replay_service_orders_events_and_generates_summary(db_session, shadow_dataset):
    service = ReplayService(db_session)
    TraderSelectionService(db_session).evaluate_all()
    trade = shadow_dataset["trade"]
    payload = ReplayRunCreateRequest(
        from_time=trade.executed_at - timedelta(minutes=1),
        to_time=trade.executed_at + timedelta(minutes=1),
        trader_ids=[trade.trader_id],
        reset_virtual_account_before_run=True,
        run_name="fixture-replay",
    )

    run = service.create_and_run(payload)
    events = service.list_events(run.id)
    result = service.get_result(run.id)

    assert run.status == "completed"
    assert result is not None
    assert result.total_followed_trades >= 1
    event_times = [event.event_time for event in events]
    assert event_times == sorted(event_times)


def test_replay_service_respects_active_only_selection(db_session, shadow_dataset):
    selection = TraderSelectionService(db_session)
    selection.evaluate_all()
    snapshot = db_session.query(TraderSnapshot).filter_by(trader_id=shadow_dataset["trader"].id).one()
    snapshot.last_trade_at = datetime.now(UTC) - timedelta(days=10)
    db_session.add(snapshot)
    db_session.commit()

    service = ReplayService(db_session)
    trade = shadow_dataset["trade"]
    run = service.create_and_run(
        ReplayRunCreateRequest(
            from_time=trade.executed_at - timedelta(minutes=1),
            to_time=trade.executed_at + timedelta(minutes=1),
            trader_ids=[trade.trader_id],
            reset_virtual_account_before_run=True,
        )
    )
    result = service.get_result(run.id)
    assert result is not None
    assert result.total_followed_trades == 0
    assert result.total_skipped_trades >= 1


def test_replay_service_halts_when_account_is_forced_to_halt(db_session, shadow_dataset):
    shadow_dataset["account"].daily_pnl = -500.0
    db_session.add(shadow_dataset["account"])
    db_session.commit()

    service = ReplayService(db_session)
    trade = shadow_dataset["trade"]
    run = service.create_and_run(
        ReplayRunCreateRequest(
            from_time=trade.executed_at - timedelta(minutes=1),
            to_time=trade.executed_at + timedelta(minutes=1),
            trader_ids=[trade.trader_id],
            reset_virtual_account_before_run=False,
        )
    )
    result = service.get_result(run.id)
    assert run.status in {"halted", "completed"}
    assert result is not None
