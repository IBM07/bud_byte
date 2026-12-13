"""Telegram webhook: verify, de-duplicate, rate-limit, enqueue. Must answer fast (no LLM work)."""

from __future__ import annotations

import hmac
from typing import Any

import structlog
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from redis.exceptions import WatchError

from budbyte_api.queue import Lane, push_commands
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings, secret

router = APIRouter(tags=["telegram"])
log = structlog.get_logger()

DEDUPE_TTL_SECONDS = 24 * 3600
CHAT_RATE_LIMIT_PER_MINUTE = 20
RATE_WINDOW_SECONDS = 60


class TgChat(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: int
    type: str


class TgUser(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: int
    username: str | None = None
    first_name: str | None = None


class TgMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    message_id: int
    chat: TgChat
    text: str | None = None
    from_: TgUser | None = Field(default=None, alias="from")
    forward_origin: dict[str, Any] | None = None  # set when the user forwarded someone's message
    reply_markup: dict[str, Any] | None = None  # the inline keyboard, on the bot's own messages


class TgCallback(BaseModel):
    """An inline button press."""

    model_config = ConfigDict(extra="ignore")
    id: str
    from_: TgUser = Field(alias="from")
    message: TgMessage | None = None
    data: str | None = None


class TgUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    update_id: int
    message: TgMessage | None = None
    callback_query: TgCallback | None = None


class Ack(BaseModel):
    ok: bool


def _keyboard_rows(markup: dict[str, Any] | None) -> list[list[list[str]]]:
    """[[label, callback_data], ...] rows of the callback buttons on a message."""
    raw_rows: list[list[dict[str, Any]]] = (markup or {}).get("inline_keyboard", [])
    rows: list[list[list[str]]] = []
    for raw in raw_rows:
        kept = [
            [str(b.get("text", "")), str(b["callback_data"])] for b in raw if b.get("callback_data")
        ]
        if kept:
            rows.append(kept)
    return rows


def _eq(a: str | None, b: str | None) -> bool:
    return a is not None and b is not None and hmac.compare_digest(a.encode(), b.encode())


async def _within_rate_limit(redis: Any, keys: RedisKeys, chat_id: int) -> bool:
    """Fixed-window limiter per chat. Protects free-tier quotas from a single noisy chat."""
    key = keys.tg_chat_rate(chat_id)
    # One MULTI: create the window with its TTL (SET NX EX) and count in it, so a new counter
    # never exists without a TTL and concurrent requests cannot shift the window.
    async with redis.pipeline(transaction=True) as pipe:
        pipe.set(key, 0, ex=RATE_WINDOW_SECONDS, nx=True)
        pipe.incr(key)
        pipe.ttl(key)
        _, count, ttl = await pipe.execute()
    if int(ttl) < 0:
        # Self-heal a legacy counter stuck without a TTL (it would rate-limit the chat forever).
        await redis.expire(key, RATE_WINDOW_SECONDS)
    return int(count) <= CHAT_RATE_LIMIT_PER_MINUTE


async def _claim_and_enqueue(
    redis: Any, keys: RedisKeys, dedupe_key: str, job: dict[str, Any]
) -> bool:
    """Mark the update seen AND queue its job in one transaction. False if already seen.

    Both writes land together or not at all, so a failure (or a lost reply) can never leave
    an update marked "seen" with no job queued, and no cleanup call is needed.
    """
    async with redis.pipeline(transaction=True) as pipe:
        try:
            await pipe.watch(dedupe_key)
            if await pipe.exists(dedupe_key):
                return False
            pipe.multi()
            pipe.set(dedupe_key, "1", ex=DEDUPE_TTL_SECONDS)
            push_commands(pipe, keys, Lane.INTERACTIVE, job)
            await pipe.execute()
        except WatchError:
            # Usually a concurrent delivery of the same update claimed it first, but redis-py
            # also raises WatchError when the connection drops mid-WATCH. Ack as a duplicate
            # only when the mark really exists; otherwise fail (500) so Telegram retries.
            if await redis.exists(dedupe_key):
                return False
            raise
    return True


async def ingest_update(redis: Any, keys: RedisKeys, raw: object) -> None:
    """Validate, filter, de-duplicate, rate-limit and enqueue one Telegram update.

    Shared by the webhook and ``budbyte-dev-poll``. Unusable updates are dropped (logged);
    storage errors propagate so the caller (Telegram's retry, or the poller) can retry.
    """
    try:
        update = TgUpdate.model_validate(raw)
    except ValidationError:
        # Acknowledge so Telegram does not retry an update we will never understand.
        log.warning("tg.update.unparseable")
        return

    press = update.callback_query
    msg = press.message if press else update.message
    # v1 handles private chats only; groups are ignored (abuse surface).
    if msg is None or msg.chat.type != "private":
        return

    dedupe_key = keys.tg_update(update.update_id)
    # Cheap early exit so Telegram retries of a queued update don't spend the chat's quota.
    # Not the source of truth: _claim_and_enqueue re-checks atomically.
    if await redis.exists(dedupe_key):
        log.info("tg.update.duplicate", update_id=update.update_id)
        return
    if not await _within_rate_limit(redis, keys, msg.chat.id):
        log.warning("tg.update.rate_limited", chat_id=msg.chat.id)
        return

    # For a button press the message is the bot's own, so the sender comes from the press.
    sender = press.from_ if press else msg.from_
    job: dict[str, Any] = {
        "type": "tg.callback" if press else "tg.message",
        "update_id": update.update_id,
        "chat_id": msg.chat.id,
        "message_id": msg.message_id,
        "from_id": sender.id if sender else msg.chat.id,
        "username": sender.username if sender else None,
        "first_name": sender.first_name if sender else None,
    }
    if press:
        job |= {"callback_id": press.id, "data": press.data or ""}
        if msg.text is not None:  # lets a button edit extend the reply instead of replacing it
            job["message_text"] = msg.text
            job["message_buttons"] = _keyboard_rows(msg.reply_markup)
    else:
        job["text"] = msg.text or ""
        job["forwarded"] = msg.forward_origin is not None  # forwarded text is not the user's own
    # Any exception propagates with nothing claimed, so a retry is processed.
    if not await _claim_and_enqueue(redis, keys, dedupe_key, job):
        log.info("tg.update.duplicate", update_id=update.update_id)
        return
    log.info("tg.update.enqueued", update_id=update.update_id)


@router.post("/tg/webhook/{path_secret}", response_model=Ack, include_in_schema=False)
async def telegram_webhook(
    path_secret: str,
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> Ack:
    settings: Settings = request.app.state.settings
    # Secrets are checked BEFORE the body is parsed, so a wrong path is always a plain 404
    # (no 422 validation details that would reveal the endpoint exists).
    if not _eq(path_secret, secret(settings.telegram_path_secret)):
        raise HTTPException(status_code=404)
    if not _eq(x_telegram_bot_api_secret_token, secret(settings.telegram_webhook_secret)):
        raise HTTPException(status_code=401)

    try:
        raw = await request.json()
    except ValueError:
        log.warning("tg.update.unparseable")
        return Ack(ok=True)
    await ingest_update(request.app.state.redis, request.app.state.keys, raw)
    return Ack(ok=True)
