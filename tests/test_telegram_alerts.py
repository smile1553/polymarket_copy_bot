from datetime import UTC, datetime

from app.core.enums import ControlStatus, HealthStatus, NotificationStatus
from app.integrations.telegram.alert_formatter import TelegramAlertFormatter
from app.integrations.telegram.alerts import TelegramAlertRunner
from app.models.execution import ExecutionRequest
from app.models.notification import Notification
from app.models.shadow_runner import ShadowRunnerEvent, ShadowRunnerState
from app.models.safety_review import SecurityReviewReport
from app.models.strategy import StrategyConfig
from app.models.system import SystemHealthLog
from app.services.execution.execution_service import ExecutionService
from app.services.notification_rules import NotificationEvent, NotificationRulesEngine
from app.services.notification_service import NotificationService


class _FakeTelegramClient:
    def __init__(self):
        self.messages: list[tuple[int, str]] = []

    def send_message(self, chat_id: int, text: str, keyboard=None):
        self.messages.append((chat_id, text))
        return {"ok": True}


def test_notification_rules_trigger_priority_alerts(db_session, execution_dataset):
    db_session.add(
        SystemHealthLog(
            component="api",
            status=HealthStatus.FAILED,
            message="Database ping failed during health check.",
        )
    )
    db_session.add(
        ExecutionRequest(
            signal_id_ref=execution_dataset["signal"].id,
            execution_mode="dry_run",
            requested_action="place_order",
            trader_id_ref=execution_dataset["trader"].id,
            market_id_ref=execution_dataset["market"].id,
            outcome_id_ref=execution_dataset["outcome"].id,
            side="buy",
            requested_price=0.61,
            requested_quantity=10.0,
            status="rejected",
            failure_reason="Signal status is not valid for execution requests.",
        )
    )
    db_session.add(
        SecurityReviewReport(
            report_name="local-security-review",
            environment_name="local",
            overall_status="fail",
            findings_total=3,
            findings_critical=1,
            findings_high=1,
            findings_medium=1,
            findings_low=0,
            report_json="{}",
            notes="fixture",
            generated_at=datetime.now(UTC),
        )
    )
    control = db_session.query(StrategyConfig).filter(StrategyConfig.config_key == "system_control_status").one()
    control.config_value = ControlStatus.EMERGENCY_STOPPED
    db_session.add(control)
    db_session.commit()

    events = NotificationRulesEngine(db_session).collect_priority_events()
    event_types = {event.event_type for event in events}

    assert "system_health_not_ok" in event_types
    assert "execution_request_rejected" in event_types
    assert "security_review_critical" in event_types
    assert "emergency_stop_active" in event_types


def test_telegram_alert_formatter_is_human_readable():
    formatter = TelegramAlertFormatter()
    text = formatter.format(
        NotificationEvent(
            event_type="execution_request_rejected",
            severity="warning",
            dedupe_key="execution_rejected:1",
            title="有一筆 execution 被擋下來了",
            message="Signal status is not valid for execution requests.",
            context={"execution_request_id": 1},
        )
    )

    assert "⚠️" in text
    assert "有一筆 execution 被擋下來了" in text
    assert "目前沒有真的送出去" in text
    assert "{" not in text


def test_notification_service_dedupes_one_shot_events(db_session):
    service = NotificationService(db_session)
    service.send_event("telegram", "123", "alert:execution_request_rejected:1", "body", lambda *_: None)

    should_send = service.should_send_event(
        channel="telegram",
        recipient="123",
        dedupe_key="alert:execution_request_rejected:1",
        cooldown_seconds=0,
        one_shot=True,
    )

    assert should_send is False


def test_notification_service_suppresses_repeated_cooldown_events(db_session):
    service = NotificationService(db_session)
    service.send_event("telegram", "123", "alert:system_health_not_ok:failed", "body", lambda *_: None)

    should_send = service.should_send_event(
        channel="telegram",
        recipient="123",
        dedupe_key="alert:system_health_not_ok:failed",
        cooldown_seconds=1800,
        one_shot=False,
    )

    assert should_send is False


def test_telegram_alert_runner_sends_and_persists_notifications(db_session, execution_dataset, monkeypatch):
    fake_client = _FakeTelegramClient()
    db_session.add(
        ExecutionRequest(
            signal_id_ref=execution_dataset["signal"].id,
            execution_mode="dry_run",
            requested_action="place_order",
            trader_id_ref=execution_dataset["trader"].id,
            market_id_ref=execution_dataset["market"].id,
            outcome_id_ref=execution_dataset["outcome"].id,
            side="buy",
            requested_price=0.61,
            requested_quantity=10.0,
            status="rejected",
            failure_reason="Signal status is not valid for execution requests.",
        )
    )
    db_session.commit()

    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_alerts_enabled", True)
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", "12345")

    runner = TelegramAlertRunner(client=fake_client, session_factory=lambda: db_session)
    sent = runner.run_once()

    assert sent == 1
    assert len(fake_client.messages) == 1
    assert fake_client.messages[0][0] == 12345
    assert "execution 被擋下來" in fake_client.messages[0][1]
    notifications = db_session.query(Notification).all()
    assert len(notifications) == 1
    assert notifications[0].status == NotificationStatus.SENT


def test_telegram_alert_runner_returns_zero_when_no_alerts(db_session, monkeypatch):
    fake_client = _FakeTelegramClient()
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_alerts_enabled", True)
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", "12345")

    runner = TelegramAlertRunner(client=fake_client, session_factory=lambda: db_session)
    sent = runner.run_once()

    assert sent == 0
    assert fake_client.messages == []


def test_telegram_alert_runner_does_not_repeat_same_rejected_execution(db_session, execution_dataset, monkeypatch):
    fake_client = _FakeTelegramClient()
    db_session.add(
        ExecutionRequest(
            signal_id_ref=execution_dataset["signal"].id,
            execution_mode="dry_run",
            requested_action="place_order",
            trader_id_ref=execution_dataset["trader"].id,
            market_id_ref=execution_dataset["market"].id,
            outcome_id_ref=execution_dataset["outcome"].id,
            side="buy",
            requested_price=0.61,
            requested_quantity=10.0,
            status="rejected",
            failure_reason="Signal status is not valid for execution requests.",
        )
    )
    db_session.commit()

    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_alerts_enabled", True)
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", "12345")

    runner = TelegramAlertRunner(client=fake_client, session_factory=lambda: db_session)
    assert runner.run_once() == 1
    assert runner.run_once() == 0
    assert len(fake_client.messages) == 1


def test_notification_rules_trigger_connector_health_not_ok(db_session, monkeypatch):
    service = ExecutionService(db_session)

    def fake_health():
        from app.schemas.execution import ConnectorHealthResponse

        return [
            ConnectorHealthResponse(
                venue_name="polymarket_stub",
                ok=False,
                mode="stub",
                message="Stub connector health check failed.",
                payload={"reason": "fixture"},
            )
        ]

    monkeypatch.setattr(service, "connector_health", fake_health)
    engine = NotificationRulesEngine(db_session)
    engine.execution = service

    events = engine.collect_priority_events()

    assert any(event.event_type == "connector_health_not_ok" for event in events)


def test_notification_rules_trigger_runner_problem_events(db_session):
    state = ShadowRunnerState(
        runner_name="default-live-shadow-runner",
        status="error",
        last_error_message="fixture runner error",
    )
    db_session.add(state)
    db_session.flush()
    db_session.add(
        ShadowRunnerEvent(
            runner_state_id_ref=state.id,
            event_time=datetime.now(UTC),
            event_type="cycle_failed",
            severity="critical",
            message="shadow runner 這輪失敗了。",
            payload_json='{"cycle_id":1}',
        )
    )
    db_session.commit()

    events = NotificationRulesEngine(db_session).collect_priority_events()

    assert any(event.event_type == "shadow_runner_state_problem" for event in events)
    assert any(event.event_type == "shadow_runner_event_problem" for event in events)
