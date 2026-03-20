from __future__ import annotations

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.integrations.telegram.client import TelegramBotClient
from app.integrations.telegram.handlers import TelegramCommandHandler
from app.integrations.telegram.schemas import TelegramIncomingCallback, TelegramIncomingMessage


def run_polling() -> None:
    settings = get_settings()
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured. Telegram bot stays disabled.")

    client = TelegramBotClient(settings.telegram_bot_token)
    offset: int | None = None
    while True:
        updates = client.get_updates(offset=offset, timeout=settings.telegram_poll_timeout_seconds)
        if not updates.ok or not isinstance(updates.result, list):
            continue
        for update in updates.result:
            update_id = int(update.get("update_id", 0))
            offset = update_id + 1
            callback_query = update.get("callback_query")
            if isinstance(callback_query, dict):
                message = callback_query.get("message") or {}
                chat = message.get("chat") or {}
                data = callback_query.get("data")
                message_id = message.get("message_id")
                if isinstance(data, str) and "id" in chat and message_id is not None:
                    incoming_callback = TelegramIncomingCallback(
                        chat_id=int(chat["id"]),
                        message_id=int(message_id),
                        data=data,
                        callback_query_id=str(callback_query.get("id")) if callback_query.get("id") is not None else None,
                        username=(callback_query.get("from") or {}).get("username"),
                        first_name=(callback_query.get("from") or {}).get("first_name"),
                    )
                    with SessionLocal() as db:
                        reply = TelegramCommandHandler(db).handle_callback(incoming_callback)
                    if reply.callback_query_id:
                        client.answer_callback_query(reply.callback_query_id)
                    client.edit_message(
                        chat_id=incoming_callback.chat_id,
                        message_id=incoming_callback.message_id,
                        text=reply.text,
                        keyboard=reply.keyboard,
                    )
                continue
            message = update.get("message") or update.get("edited_message")
            if not isinstance(message, dict):
                continue
            text = message.get("text")
            chat = message.get("chat") or {}
            if not isinstance(text, str) or "id" not in chat:
                continue
            incoming = TelegramIncomingMessage(
                chat_id=int(chat["id"]),
                text=text,
                username=(message.get("from") or {}).get("username"),
                first_name=(message.get("from") or {}).get("first_name"),
            )
            with SessionLocal() as db:
                reply = TelegramCommandHandler(db).handle_message(incoming)
            client.send_message(chat_id=incoming.chat_id, text=reply.text, keyboard=reply.keyboard)


if __name__ == "__main__":
    run_polling()
