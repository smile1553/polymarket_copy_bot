from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class TelegramCommand:
    name: str
    argument: str | None = None


@dataclass(slots=True)
class TelegramIncomingMessage:
    chat_id: int
    text: str
    username: str | None = None
    first_name: str | None = None


@dataclass(slots=True)
class TelegramIncomingCallback:
    chat_id: int
    message_id: int
    data: str
    callback_query_id: str | None = None
    username: str | None = None
    first_name: str | None = None


@dataclass(slots=True)
class TelegramInlineButton:
    text: str
    callback_data: str


@dataclass(slots=True)
class TelegramReply:
    text: str
    authorized: bool = True
    keyboard: list[list[TelegramInlineButton]] | None = None
    edit_message: bool = False
    callback_query_id: str | None = None
