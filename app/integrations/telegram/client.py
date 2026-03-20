from __future__ import annotations

import json
from dataclasses import dataclass
from urllib import parse, request

from app.integrations.telegram.schemas import TelegramInlineButton


@dataclass(slots=True)
class TelegramApiResponse:
    ok: bool
    result: list[dict[str, object]] | dict[str, object] | None


class TelegramBotClient:
    """Minimal Telegram Bot API client using the standard library only."""

    def __init__(self, token: str):
        self.base_url = f"https://api.telegram.org/bot{token}"

    def get_updates(self, offset: int | None = None, timeout: int = 20) -> TelegramApiResponse:
        payload = {"timeout": timeout}
        if offset is not None:
            payload["offset"] = offset
        return self._post_json("getUpdates", payload)

    def send_message(
        self,
        chat_id: int,
        text: str,
        keyboard: list[list[TelegramInlineButton]] | None = None,
    ) -> TelegramApiResponse:
        payload: dict[str, object] = {"chat_id": chat_id, "text": text}
        if keyboard is not None:
            payload["reply_markup"] = json.dumps(self._inline_keyboard_payload(keyboard))
        return self._post_json("sendMessage", payload)

    def edit_message(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        keyboard: list[list[TelegramInlineButton]] | None = None,
    ) -> TelegramApiResponse:
        payload: dict[str, object] = {"chat_id": chat_id, "message_id": message_id, "text": text}
        if keyboard is not None:
            payload["reply_markup"] = json.dumps(self._inline_keyboard_payload(keyboard))
        return self._post_json("editMessageText", payload)

    def answer_callback_query(self, callback_query_id: str, text: str | None = None) -> TelegramApiResponse:
        payload: dict[str, object] = {"callback_query_id": callback_query_id}
        if text:
            payload["text"] = text
        return self._post_json("answerCallbackQuery", payload)

    def _post_json(self, method: str, payload: dict[str, object]) -> TelegramApiResponse:
        data = parse.urlencode(payload).encode("utf-8")
        req = request.Request(f"{self.base_url}/{method}", data=data, method="POST")
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
        with request.urlopen(req, timeout=30) as response:
            parsed = json.loads(response.read().decode("utf-8"))
        return TelegramApiResponse(ok=parsed.get("ok", False), result=parsed.get("result"))

    def _inline_keyboard_payload(self, keyboard: list[list[TelegramInlineButton]]) -> dict[str, object]:
        return {
            "inline_keyboard": [
                [{"text": button.text, "callback_data": button.callback_data} for button in row]
                for row in keyboard
            ]
        }
