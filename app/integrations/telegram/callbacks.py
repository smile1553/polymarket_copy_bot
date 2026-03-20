from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class TelegramCallback:
    namespace: str
    value: str | None = None


class TelegramCallbackRouter:
    """Parses deterministic callback data for the Telegram monitoring menu."""

    VALID_NAMESPACES = {
        "menu",
        "signal",
        "execution",
        "position",
        "back",
        "refresh",
    }

    def parse(self, data: str) -> TelegramCallback | None:
        if not data or ":" not in data:
            return None
        namespace, value = data.split(":", maxsplit=1)
        if namespace not in self.VALID_NAMESPACES:
            return None
        return TelegramCallback(namespace=namespace, value=value or None)

    def encode(self, namespace: str, value: str) -> str:
        if namespace not in self.VALID_NAMESPACES:
            raise ValueError(f"Unsupported callback namespace: {namespace}")
        return f"{namespace}:{value}"
