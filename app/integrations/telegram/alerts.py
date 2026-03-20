from __future__ import annotations

import time
from collections.abc import Callable

from app.core.config import get_settings
from app.core.enums import NotificationChannel
from app.db.session import SessionLocal
from app.integrations.telegram.alert_formatter import TelegramAlertFormatter
from app.integrations.telegram.client import TelegramBotClient
from app.services.notification_rules import NotificationRulesEngine
from app.services.notification_service import NotificationService


class TelegramAlertRunner:
    """Optional polling-based Telegram alert dispatcher for important monitoring events."""

    def __init__(
        self,
        client: TelegramBotClient | None = None,
        session_factory: Callable[[], object] = SessionLocal,
    ):
        self.settings = get_settings()
        self.session_factory = session_factory
        if client is not None:
            self.client = client
        elif self.settings.telegram_bot_token:
            self.client = TelegramBotClient(self.settings.telegram_bot_token)
        else:
            self.client = None
        self.formatter = TelegramAlertFormatter()

    def run_once(self) -> int:
        if not self.settings.telegram_alerts_enabled:
            return 0
        if self.client is None:
            return 0
        recipients = [str(chat_id) for chat_id in self.settings.telegram_allowed_chat_id_set]
        if not recipients:
            return 0
        with self.session_factory() as db:
            events = NotificationRulesEngine(db).collect_priority_events()
            return NotificationService(db).dispatch_events(
                channel=NotificationChannel.TELEGRAM,
                recipients=recipients,
                events=events,
                subject_builder=self.formatter.subject,
                body_builder=self.formatter.format,
                sender=self._send,
            )

    def run_forever(self) -> None:
        if not self.settings.telegram_alerts_enabled:
            raise RuntimeError("TELEGRAM_ALERTS_ENABLED is false. Alert loop stays disabled.")
        while True:
            self.run_once()
            time.sleep(self.settings.telegram_alert_poll_interval_seconds)

    def _send(self, recipient: str, body: str) -> None:
        if self.client is None:
            raise RuntimeError("Telegram client is unavailable.")
        self.client.send_message(chat_id=int(recipient), text=body)


if __name__ == "__main__":
    TelegramAlertRunner().run_forever()
