from __future__ import annotations

from sqlalchemy.orm import Session

from app.integrations.telegram.callbacks import TelegramCallbackRouter
from app.core.config import get_settings
from app.integrations.telegram.command_router import TelegramCommandRouter
from app.integrations.telegram.formatter import TelegramFormatter
from app.integrations.telegram.keyboards import TelegramKeyboardBuilder
from app.integrations.telegram.schemas import TelegramIncomingCallback, TelegramIncomingMessage, TelegramReply
from app.services.telegram_monitor_service import TelegramMonitorService


class TelegramCommandHandler:
    """Read-only Telegram command handler over existing internal services."""

    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.router = TelegramCommandRouter()
        self.callback_router = TelegramCallbackRouter()
        self.keyboards = TelegramKeyboardBuilder()
        self.formatter = TelegramFormatter()
        self.monitor = TelegramMonitorService(db)

    def handle_message(self, message: TelegramIncomingMessage) -> TelegramReply:
        if not self._is_authorized(message.chat_id):
            return TelegramReply(text=self.formatter.format_unauthorized(), authorized=False)

        command = self.router.parse(message.text)
        if command is None:
            return TelegramReply(text=self.formatter.format_unknown())

        if command.name == "/start":
            return TelegramReply(text=self.formatter.format_start(), keyboard=self.keyboards.main_menu())
        if command.name == "/help":
            return TelegramReply(text=self.formatter.format_help(), keyboard=self.keyboards.help())
        if command.name == "/overview":
            return TelegramReply(
                text=self.formatter.format_overview(self.monitor.overview()),
                keyboard=self.keyboards.overview(),
            )
        if command.name == "/alerts":
            return TelegramReply(
                text=self.formatter.format_alerts(self.monitor.alerts()),
                keyboard=self.keyboards.alerts(),
            )
        if command.name == "/recent":
            return TelegramReply(
                text=self.formatter.format_recent(self.monitor.recent()),
                keyboard=self.keyboards.alerts(),
            )
        if command.name == "/positions":
            positions = self.monitor.positions()
            return TelegramReply(
                text=self.formatter.format_positions(positions),
                keyboard=self.keyboards.positions(positions),
            )
        if command.name == "/signals":
            signals = self.monitor.signals_summary()
            return TelegramReply(
                text=self.formatter.format_signals(signals),
                keyboard=self.keyboards.signals(signals),
            )
        if command.name == "/signal":
            return self._handle_signal_detail(command.argument)
        if command.name == "/execution":
            return self._handle_execution(command.argument)
        if command.name == "/safety":
            return TelegramReply(
                text=self.formatter.format_safety(self.monitor.safety_summary()),
                keyboard=self.keyboards.safety(),
            )
        return TelegramReply(text=self.formatter.format_unknown())

    def handle_callback(self, callback: TelegramIncomingCallback) -> TelegramReply:
        if not self._is_authorized(callback.chat_id):
            return TelegramReply(
                text=self.formatter.format_unauthorized(),
                authorized=False,
                edit_message=True,
                callback_query_id=callback.callback_query_id,
            )
        parsed = self.callback_router.parse(callback.data)
        if parsed is None:
            return TelegramReply(
                text=self.formatter.format_unknown(),
                edit_message=True,
                callback_query_id=callback.callback_query_id,
                keyboard=self.keyboards.main_menu(),
            )
        if parsed.namespace in {"menu", "refresh"}:
            return self._handle_menu_callback(parsed.value, callback.callback_query_id)
        if parsed.namespace == "back":
            target = "overview" if parsed.value == "overview" else parsed.value
            if target == "main":
                return TelegramReply(
                    text=self.formatter.format_start(),
                    keyboard=self.keyboards.main_menu(),
                    edit_message=True,
                    callback_query_id=callback.callback_query_id,
                )
            return self._handle_menu_callback(target, callback.callback_query_id)
        if parsed.namespace == "signal":
            return self._signal_detail_reply(parsed.value, callback.callback_query_id, edit_message=True)
        if parsed.namespace == "execution":
            return self._execution_detail_reply(parsed.value, callback.callback_query_id, edit_message=True)
        if parsed.namespace == "position":
            return self._position_detail_reply(parsed.value, callback.callback_query_id, edit_message=True)
        return TelegramReply(
            text=self.formatter.format_unknown(),
            keyboard=self.keyboards.main_menu(),
            edit_message=True,
            callback_query_id=callback.callback_query_id,
        )

    def _handle_signal_detail(self, argument: str | None) -> TelegramReply:
        return self._signal_detail_reply(argument)

    def _handle_execution(self, argument: str | None) -> TelegramReply:
        if argument is None:
            requests = self.monitor.execution_summary()
            return TelegramReply(
                text=self.formatter.format_execution_summary(requests),
                keyboard=self.keyboards.executions(requests),
            )
        return self._execution_detail_reply(argument)

    def _signal_detail_reply(
        self,
        argument: str | None,
        callback_query_id: str | None = None,
        edit_message: bool = False,
    ) -> TelegramReply:
        if argument is None or not argument.isdigit():
            return TelegramReply(text=self.formatter.format_bad_argument("/signal"))
        signal = self.monitor.signal_detail(int(argument))
        if signal is None:
            return TelegramReply(text=self.formatter.format_not_found("signal", argument))
        return TelegramReply(
            text=self.formatter.format_signal_detail(signal),
            keyboard=self.keyboards.signal_detail(),
            edit_message=edit_message,
            callback_query_id=callback_query_id,
        )

    def _execution_detail_reply(
        self,
        argument: str | None,
        callback_query_id: str | None = None,
        edit_message: bool = False,
    ) -> TelegramReply:
        if argument is None or not argument.isdigit():
            return TelegramReply(text=self.formatter.format_bad_argument("/execution"))
        request = self.monitor.execution_detail(int(argument))
        if request is None:
            return TelegramReply(text=self.formatter.format_not_found("execution", argument))
        return TelegramReply(
            text=self.formatter.format_execution_detail(request),
            keyboard=self.keyboards.execution_detail(),
            edit_message=edit_message,
            callback_query_id=callback_query_id,
        )

    def _position_detail_reply(
        self,
        argument: str | None,
        callback_query_id: str | None = None,
        edit_message: bool = False,
    ) -> TelegramReply:
        if argument is None or not argument.isdigit():
            return TelegramReply(text=self.formatter.format_bad_argument("/position"))
        position = self.monitor.position_detail(int(argument))
        if position is None:
            return TelegramReply(text=self.formatter.format_not_found("position", argument))
        return TelegramReply(
            text=self.formatter.format_position_detail(position),
            keyboard=self.keyboards.position_detail(),
            edit_message=edit_message,
            callback_query_id=callback_query_id,
        )

    def _handle_menu_callback(self, target: str | None, callback_query_id: str | None) -> TelegramReply:
        if target == "overview":
            return TelegramReply(
                text=self.formatter.format_overview(self.monitor.overview()),
                keyboard=self.keyboards.overview(),
                edit_message=True,
                callback_query_id=callback_query_id,
            )
        if target == "alerts":
            return TelegramReply(
                text=self.formatter.format_alerts(self.monitor.alerts()),
                keyboard=self.keyboards.alerts(),
                edit_message=True,
                callback_query_id=callback_query_id,
            )
        if target == "positions":
            positions = self.monitor.positions()
            return TelegramReply(
                text=self.formatter.format_positions(positions),
                keyboard=self.keyboards.positions(positions),
                edit_message=True,
                callback_query_id=callback_query_id,
            )
        if target == "signals":
            signals = self.monitor.signals_summary()
            return TelegramReply(
                text=self.formatter.format_signals(signals),
                keyboard=self.keyboards.signals(signals),
                edit_message=True,
                callback_query_id=callback_query_id,
            )
        if target == "execution":
            requests = self.monitor.execution_summary()
            return TelegramReply(
                text=self.formatter.format_execution_summary(requests),
                keyboard=self.keyboards.executions(requests),
                edit_message=True,
                callback_query_id=callback_query_id,
            )
        if target == "safety":
            return TelegramReply(
                text=self.formatter.format_safety(self.monitor.safety_summary()),
                keyboard=self.keyboards.safety(),
                edit_message=True,
                callback_query_id=callback_query_id,
            )
        return TelegramReply(
            text=self.formatter.format_start(),
            keyboard=self.keyboards.main_menu(),
            edit_message=True,
            callback_query_id=callback_query_id,
        )

    def _is_authorized(self, chat_id: int) -> bool:
        allowed = self.settings.telegram_allowed_chat_id_set
        if not allowed:
            return True
        return chat_id in allowed
