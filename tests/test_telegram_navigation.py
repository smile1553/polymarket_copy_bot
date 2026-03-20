from app.core.config import get_settings
from app.integrations.telegram.callbacks import TelegramCallbackRouter
from app.integrations.telegram.handlers import TelegramCommandHandler
from app.integrations.telegram.keyboards import TelegramKeyboardBuilder
from app.integrations.telegram.schemas import TelegramIncomingCallback, TelegramIncomingMessage
from app.schemas.execution import ExecutionRequestCreateRequest
from app.services.execution.execution_service import ExecutionService


def test_telegram_callback_router_parses_expected_patterns():
    router = TelegramCallbackRouter()

    parsed = router.parse("menu:overview")
    assert parsed is not None
    assert parsed.namespace == "menu"
    assert parsed.value == "overview"

    signal = router.parse("signal:3")
    assert signal is not None
    assert signal.namespace == "signal"
    assert signal.value == "3"

    assert router.parse("bad-format") is None


def test_telegram_keyboard_builder_renders_main_menu():
    keyboard = TelegramKeyboardBuilder().main_menu()

    flattened = [button.text for row in keyboard for button in row]
    assert "📍 目前狀態" in flattened
    assert "🔔 最近提醒" in flattened
    assert "📦 持倉" in flattened
    assert "📡 訊號" in flattened
    assert "⚙️ Execution" in flattened
    assert "🛡️ 安全狀態" in flattened


def test_start_returns_button_driven_main_menu(db_session, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", None)

    reply = TelegramCommandHandler(db_session).handle_message(
        TelegramIncomingMessage(chat_id=1, text="/start")
    )

    assert "主選單" in reply.text
    assert reply.keyboard is not None
    assert any(button.text == "📍 目前狀態" for row in reply.keyboard for button in row)


def test_callback_navigation_overview_and_back_to_main(db_session, analytics_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", None)
    handler = TelegramCommandHandler(db_session)

    overview = handler.handle_callback(
        TelegramIncomingCallback(chat_id=1, message_id=100, data="menu:overview", callback_query_id="cb-1")
    )
    assert overview.edit_message is True
    assert "📍 目前狀態" in overview.text
    assert any(button.text == "重新整理" for row in overview.keyboard or [] for button in row)

    back = handler.handle_callback(
        TelegramIncomingCallback(chat_id=1, message_id=100, data="back:main", callback_query_id="cb-2")
    )
    assert "主選單" in back.text
    assert any(button.text == "📦 持倉" for row in back.keyboard or [] for button in row)


def test_callback_navigation_positions_list_detail_and_back(db_session, analytics_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", None)
    handler = TelegramCommandHandler(db_session)

    listing = handler.handle_callback(
        TelegramIncomingCallback(chat_id=1, message_id=101, data="menu:positions", callback_query_id="cb-3")
    )
    assert "📦 目前持倉" in listing.text
    position_button = next(
        button for row in listing.keyboard or [] for button in row if button.callback_data.startswith("position:")
    )

    detail = handler.handle_callback(
        TelegramIncomingCallback(chat_id=1, message_id=101, data=position_button.callback_data, callback_query_id="cb-4")
    )
    assert "📦 Position #" in detail.text
    assert any(button.text == "回到持倉列表" for row in detail.keyboard or [] for button in row)

    back = handler.handle_callback(
        TelegramIncomingCallback(chat_id=1, message_id=101, data="back:positions", callback_query_id="cb-5")
    )
    assert "📦 目前持倉" in back.text


def test_callback_navigation_signals_list_detail_and_refresh(db_session, execution_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", None)
    handler = TelegramCommandHandler(db_session)

    listing = handler.handle_callback(
        TelegramIncomingCallback(chat_id=1, message_id=102, data="menu:signals", callback_query_id="cb-6")
    )
    assert "📡 最近訊號" in listing.text
    signal_button = next(
        button for row in listing.keyboard or [] for button in row if button.callback_data.startswith("signal:")
    )

    detail = handler.handle_callback(
        TelegramIncomingCallback(chat_id=1, message_id=102, data=signal_button.callback_data, callback_query_id="cb-7")
    )
    assert "📡 Signal #" in detail.text
    assert any(button.text == "回到訊號列表" for row in detail.keyboard or [] for button in row)

    refreshed = handler.handle_callback(
        TelegramIncomingCallback(chat_id=1, message_id=102, data="refresh:signals", callback_query_id="cb-8")
    )
    assert "📡 最近訊號" in refreshed.text


def test_callback_navigation_execution_list_detail_and_refresh(db_session, execution_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", None)
    handler = TelegramCommandHandler(db_session)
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
            requested_quantity=10.0,
        )
    )

    listing = handler.handle_callback(
        TelegramIncomingCallback(chat_id=1, message_id=103, data="menu:execution", callback_query_id="cb-9")
    )
    assert "🧭 最近執行請求" in listing.text
    execution_button = next(
        button for row in listing.keyboard or [] for button in row if button.callback_data == f"execution:{request.id}"
    )

    detail = handler.handle_callback(
        TelegramIncomingCallback(chat_id=1, message_id=103, data=execution_button.callback_data, callback_query_id="cb-10")
    )
    assert f"🧭 Execution #{request.id}" in detail.text
    assert any(button.text == "回到 execution 列表" for row in detail.keyboard or [] for button in row)

    refreshed = handler.handle_callback(
        TelegramIncomingCallback(chat_id=1, message_id=103, data="refresh:execution", callback_query_id="cb-11")
    )
    assert "🧭 最近執行請求" in refreshed.text


def test_callback_navigation_alerts_and_safety(db_session, execution_dataset, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_allowed_chat_ids", None)
    handler = TelegramCommandHandler(db_session)

    alerts = handler.handle_callback(
        TelegramIncomingCallback(chat_id=1, message_id=104, data="menu:alerts", callback_query_id="cb-12")
    )
    assert "🔔 最近要注意的事" in alerts.text

    safety = handler.handle_callback(
        TelegramIncomingCallback(chat_id=1, message_id=104, data="menu:safety", callback_query_id="cb-13")
    )
    assert "🛡️ 安全摘要" in safety.text
