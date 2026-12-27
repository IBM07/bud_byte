"""Editing a Telegram reply to say that a to-do was picked up. An edit makes no sound."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast

import structlog

from budbyte_api.graphs.commitments import describe
from budbyte_api.models import Commitment
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.telegram.client import TelegramClient, TelegramError
from budbyte_api.telegram.text import TG_MESSAGE_LIMIT
from budbyte_api.telegram.todo_buttons import Buttons, added_buttons

log = structlog.get_logger()

REPLY_TTL_SECONDS = 3600
ZONE_HINT = "(times in UTC; send /timezone and your city, then tell me this time again)"


async def remember_reply(
    redis: Any,
    keys: RedisKeys,
    reply_id: str,
    *,
    chat_id: int,
    sent: Any,
    text: str,
    buttons: Buttons | None,
) -> None:
    """Keep where a reply went, so the background step can edit it."""
    message_id = cast(dict[str, Any], sent).get("message_id") if isinstance(sent, dict) else None
    if message_id is None:
        return
    state: dict[str, Any] = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "buttons": buttons or [],
    }
    await redis.set(keys.tg_reply(reply_id), json.dumps(state), ex=REPLY_TTL_SECONDS)


def added_note(rows: Sequence[Commitment], now: datetime, tz: str, *, zone_hint: bool) -> str:
    items = [describe(row, now, tz) for row in rows]
    head = "📌 Added to your to-dos:"
    many = "\n".join([head, *(f"• {i}" for i in items)])
    note = f"{head} {items[0]}" if len(items) == 1 else many
    return f"{note}\n{ZONE_HINT}" if zone_hint else note


async def note_added(
    tg: TelegramClient,
    redis: Any,
    keys: RedisKeys,
    reply_id: str,
    rows: Sequence[Commitment],
    now: datetime,
    tz: str,
    *,
    zone_hint: bool,
) -> None:
    """Add the note and Undo to the reply. Does nothing when there is no Telegram reply, or it
    was done already. The to-do is saved either way, so a failure is only logged."""
    raw = await redis.get(keys.tg_reply(reply_id))
    if raw is None or not rows:
        return
    state = json.loads(raw)
    saved: Buttons = [[(b[0], b[1]) for b in row] for row in state["buttons"]]
    buttons = saved + added_buttons([(row.id, row.title) for row in rows])
    note = added_note(rows, now, tz, zone_hint=zone_hint)
    text = f"{state['text']}\n\n{note}"
    try:
        if len(text) <= TG_MESSAGE_LIMIT:
            await tg.edit_message_text(state["chat_id"], state["message_id"], text, buttons=buttons)
        else:
            await tg.send_message(state["chat_id"], note, buttons=buttons)
    except TelegramError as exc:
        log.warning("commitments.note_failed", error=type(exc).__name__)
        return
    await redis.delete(keys.tg_reply(reply_id))
