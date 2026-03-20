from app.core.enums import SignalWorkflowStatus
from app.core.config import get_settings
from app.integrations.telegram.handlers import TelegramCommandHandler
from app.integrations.telegram.schemas import TelegramIncomingMessage
from app.schemas.execution import ExecutionRequestCreateRequest
from app.services.execution.deployment_checklist_service import DeploymentChecklistService
from app.services.execution.execution_service import ExecutionService
from app.services.execution.readiness_service import ReadinessService
from app.services.execution.security_review_service import SecurityReviewService
from app.services.execution.threat_model_service import ThreatModelService
from app.services.paper_execution_service import PaperExecutionService
from app.services.trader_selection_service import TraderSelectionService


def test_telegram_handler_rejects_unauthorized_chat(db_session, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", "999999")

    reply = TelegramCommandHandler(db_session).handle_message(
        TelegramIncomingMessage(chat_id=1, text="/overview")
    )

    assert reply.authorized is False
    assert "沒有查看權限" in reply.text


def test_telegram_handler_overview_positions_and_signals_commands(db_session, analytics_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", None)
    TraderSelectionService(db_session).evaluate_all()
    handler = TelegramCommandHandler(db_session)

    overview = handler.handle_message(TelegramIncomingMessage(chat_id=1, text="/overview"))
    positions = handler.handle_message(TelegramIncomingMessage(chat_id=1, text="/positions"))
    signals = handler.handle_message(TelegramIncomingMessage(chat_id=1, text="/signals"))
    recent = handler.handle_message(TelegramIncomingMessage(chat_id=1, text="/recent"))

    assert "📍 目前狀態" in overview.text
    assert "📦 目前持倉" in positions.text
    assert "📡 最近訊號" in signals.text
    assert "🕒 最近動態" in recent.text
    assert "active traders" in overview.text
    assert overview.keyboard is not None
    assert positions.keyboard is not None
    assert signals.keyboard is not None


def test_telegram_handler_signal_detail_for_approved_but_not_paper_executed(
    db_session, execution_dataset, monkeypatch
):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", None)
    signal = execution_dataset["signal"]

    reply = TelegramCommandHandler(db_session).handle_message(
        TelegramIncomingMessage(chat_id=1, text=f"/signal {signal.id}")
    )

    assert "已經通過審核" in reply.text
    assert "還沒真的變成 paper execution" in reply.text


def test_telegram_handler_signal_detail_for_rejected_signal(db_session, execution_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", None)
    signal = execution_dataset["signal"]
    signal.status = SignalWorkflowStatus.REJECTED
    db_session.add(signal)
    db_session.commit()

    reply = TelegramCommandHandler(db_session).handle_message(
        TelegramIncomingMessage(chat_id=1, text=f"/signal {signal.id}")
    )

    assert "已經被拒絕了" in reply.text
    assert "先當作收掉" in reply.text


def test_telegram_handler_signal_detail_with_direct_paper_execution_and_mixed_venue_statuses(
    db_session, execution_dataset, monkeypatch
):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", None)
    signal = execution_dataset["signal"]

    PaperExecutionService(db_session).execute_approved_signal(signal, actor="telegram-test")
    execution = ExecutionService(db_session)
    common_payload = {
        "signal_id_ref": signal.id,
        "execution_mode": "connector_stub",
        "requested_action": "place_order",
        "trader_id_ref": execution_dataset["trader"].id,
        "market_id_ref": execution_dataset["market"].id,
        "outcome_id_ref": execution_dataset["outcome"].id,
        "side": "buy",
        "requested_price": 0.61,
        "requested_quantity": 10.0,
    }
    first = execution.create_request(ExecutionRequestCreateRequest(**common_payload))
    execution.submit_to_stub(first.id)
    execution.sync_request_status(first.id)
    execution.sync_request_status(first.id)

    second = execution.create_request(ExecutionRequestCreateRequest(**common_payload))
    execution.submit_to_stub(second.id)
    execution.cancel_request(second.id)

    reply = TelegramCommandHandler(db_session).handle_message(
        TelegramIncomingMessage(chat_id=1, text=f"/signal {signal.id}")
    )

    assert "已經走到 paper execution" in reply.text
    assert "venue stub 有動過" in reply.text
    assert "filled 1" in reply.text
    assert "cancelled 1" in reply.text


def test_telegram_handler_execution_detail_mentions_non_live_mode(db_session, execution_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", None)
    execution = ExecutionService(db_session)
    signal = execution_dataset["signal"]
    request = execution.create_request(
        ExecutionRequestCreateRequest(
            signal_id_ref=signal.id,
            execution_mode="dry_run",
            requested_action="place_order",
            trader_id_ref=execution_dataset["trader"].id,
            market_id_ref=execution_dataset["market"].id,
            outcome_id_ref=execution_dataset["outcome"].id,
            side="buy",
            requested_price=0.61,
            requested_quantity=20.0,
        )
    )
    execution.execute_request(request.id)

    reply = TelegramCommandHandler(db_session).handle_message(
        TelegramIncomingMessage(chat_id=1, text=f"/execution {request.id}")
    )

    assert "dry-run" in reply.text
    assert "沒有碰任何外部下單" in reply.text


def test_telegram_handler_safety_command_summarizes_existing_artifacts(db_session, execution_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", None)

    readiness = ReadinessService(db_session)
    connector_id = readiness.list_connector_profiles()[0].id
    readiness.run_readiness_review(connector_id)
    ThreatModelService(db_session).run()
    DeploymentChecklistService(db_session).run(checklist_type="security_review", environment_name="local")
    SecurityReviewService(db_session).run(environment_name="local")

    reply = TelegramCommandHandler(db_session).handle_message(
        TelegramIncomingMessage(chat_id=1, text="/safety")
    )

    assert "🛡️ 安全摘要" in reply.text
    assert "readiness" in reply.text
    assert "security review" in reply.text
