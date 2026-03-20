from __future__ import annotations

from app.integrations.telegram.schemas import TelegramCommand


class TelegramCommandRouter:
    """Parses a Telegram text message into a read-only command contract."""

    SUPPORTED_COMMANDS = {
        "/start",
        "/help",
        "/overview",
        "/alerts",
        "/recent",
        "/positions",
        "/signals",
        "/signal",
        "/execution",
        "/safety",
    }

    def parse(self, text: str) -> TelegramCommand | None:
        cleaned = (text or "").strip()
        if not cleaned.startswith("/"):
            return None
        parts = cleaned.split(maxsplit=1)
        command_name = parts[0].split("@", maxsplit=1)[0]
        if command_name not in self.SUPPORTED_COMMANDS:
            return None
        argument = parts[1].strip() if len(parts) > 1 else None
        return TelegramCommand(name=command_name, argument=argument)
