from __future__ import annotations

from app.integrations.telegram.callbacks import TelegramCallbackRouter
from app.integrations.telegram.schemas import TelegramInlineButton
from app.services.telegram_monitor_service import (
    TelegramExecutionSummary,
    TelegramPositionSnapshot,
    TelegramSignalSummary,
)


class TelegramKeyboardBuilder:
    """Builds compact inline keyboards for mobile-friendly Telegram monitoring."""

    def __init__(self):
        self.callbacks = TelegramCallbackRouter()

    def main_menu(self) -> list[list[TelegramInlineButton]]:
        return [
            [self._button("📍 目前狀態", self.callbacks.encode("menu", "overview"))],
            [self._button("🔔 最近提醒", self.callbacks.encode("menu", "alerts"))],
            [self._button("📦 持倉", self.callbacks.encode("menu", "positions"))],
            [self._button("📡 訊號", self.callbacks.encode("menu", "signals"))],
            [self._button("⚙️ Execution", self.callbacks.encode("menu", "execution"))],
            [self._button("🛡️ 安全狀態", self.callbacks.encode("menu", "safety"))],
        ]

    def overview(self) -> list[list[TelegramInlineButton]]:
        return self._refresh_and_back("overview")

    def alerts(self) -> list[list[TelegramInlineButton]]:
        return self._refresh_and_back("alerts")

    def positions(self, positions: list[TelegramPositionSnapshot]) -> list[list[TelegramInlineButton]]:
        rows = [
            [self._button(f"#{item.id}｜{item.side}｜{self._signed(item.unrealized_pnl)}", self.callbacks.encode("position", str(item.id)))]
            for item in positions[:5]
        ]
        return rows + self._refresh_and_back("positions")

    def position_detail(self) -> list[list[TelegramInlineButton]]:
        return [
            [self._button("回到持倉列表", self.callbacks.encode("back", "positions"))],
            [self._button("返回主選單", self.callbacks.encode("back", "main"))],
        ]

    def signals(self, signals: list[TelegramSignalSummary]) -> list[list[TelegramInlineButton]]:
        rows = [
            [self._button(f"#{item.id}｜{item.status}", self.callbacks.encode("signal", str(item.id)))]
            for item in signals[:5]
        ]
        return rows + self._refresh_and_back("signals")

    def signal_detail(self) -> list[list[TelegramInlineButton]]:
        return [
            [self._button("回到訊號列表", self.callbacks.encode("back", "signals"))],
            [self._button("返回主選單", self.callbacks.encode("back", "main"))],
        ]

    def executions(self, requests: list[TelegramExecutionSummary]) -> list[list[TelegramInlineButton]]:
        rows = [
            [self._button(f"#{item.id}｜{item.status}", self.callbacks.encode("execution", str(item.id)))]
            for item in requests[:5]
        ]
        return rows + self._refresh_and_back("execution")

    def execution_detail(self) -> list[list[TelegramInlineButton]]:
        return [
            [self._button("回到 execution 列表", self.callbacks.encode("back", "execution"))],
            [self._button("返回主選單", self.callbacks.encode("back", "main"))],
        ]

    def safety(self) -> list[list[TelegramInlineButton]]:
        return self._refresh_and_back("safety")

    def help(self) -> list[list[TelegramInlineButton]]:
        return [[self._button("打開主選單", self.callbacks.encode("back", "main"))]]

    def _refresh_and_back(self, section: str) -> list[list[TelegramInlineButton]]:
        return [
            [self._button("重新整理", self.callbacks.encode("refresh", section))],
            [self._button("返回主選單", self.callbacks.encode("back", "main"))],
        ]

    def _button(self, text: str, callback_data: str) -> TelegramInlineButton:
        return TelegramInlineButton(text=text, callback_data=callback_data)

    def _signed(self, value: float) -> str:
        return f"{value:+.2f}"
