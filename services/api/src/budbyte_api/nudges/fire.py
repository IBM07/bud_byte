"""Worker handlers: send one nudge, or one daily check-in.

Delivery is at-least-once, so each step can run again safely:
- the job names the due time it was queued for; if the row has moved on, nothing happens;
- the delivered text is kept under ``nudge_sent``, so a retry finishes the bookkeeping but
  never messages twice;
- the chat turn has a fixed id, so it is added once.
Titles are never logged."""

from __future__ import annotations

import json
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Protocol
from uuid import UUID

import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api import repo
from budbyte_api.commitments import store
from budbyte_api.commitments.recurrence import local_start
from budbyte_api.commitments.types import NudgeEntry
from budbyte_api.models import Commitment, User
from budbyte_api.nudges import activity, index, prefs
from budbyte_api.nudges.index import score
from budbyte_api.nudges.policy import Defer, Fold, checkin_is_stale, decide
from budbyte_api.nudges.prefs import NudgePrefs, next_checkin
from budbyte_api.nudges.templates import CHECKIN_ITEMS, checkin_text, nudge_text
from budbyte_api.queue import Job
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.telegram.client import TelegramRefusedError
from budbyte_api.telegram.todo_buttons import Buttons, checkin_buttons, nudge_buttons
from budbyte_api.timezones import zone_of

log = structlog.get_logger()

SENT_TTL_SECONDS = 24 * 3600
COUNT_TTL_SECONDS = 48 * 3600


class Sender(Protocol):
    async def send_message(
        self, chat_id: int, text: str, *, buttons: Buttons | None = None
    ) -> Any: ...


class Thread(Protocol):
    async def append_buddy_turn(
        self, user_id: str, *, turn_id: str, text: str, channel: str, at: datetime
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class FireContext:
    scope: Callable[[], AbstractAsyncContextManager[AsyncSession]]
    redis: Redis
    keys: RedisKeys
    tg: Sender
    thread: Thread | None
    now: Callable[[], datetime]


@dataclass(frozen=True, slots=True)
class _Sent:
    text: str
    channel: str
    ids: list[UUID]


async def _already_sent(ctx: FireContext, key: str) -> _Sent | None:
    raw = await ctx.redis.get(key)
    if raw is None:
        return None
    data = json.loads(raw)
    return _Sent(data["text"], data["channel"], [UUID(i) for i in data["ids"]])


async def _deliver(
    ctx: FireContext, key: str, chat_id: int | None, text: str, buttons: Buttons, ids: list[UUID]
) -> _Sent:
    """Message the user (``chat_id`` None: web, where the chat turn is the message)."""
    if chat_id is not None:
        try:
            await ctx.tg.send_message(chat_id, text, buttons=buttons)
        except TelegramRefusedError:  # blocked the bot, say: the chat thread still shows it
            log.warning("nudge.telegram_refused")
            chat_id = None
    channel = "web" if chat_id is None else "telegram"
    record = {"text": text, "channel": channel, "ids": [str(i) for i in ids]}
    await ctx.redis.set(key, json.dumps(record), ex=SENT_TTL_SECONDS)
    return _Sent(text, channel, ids)


async def _chat_id(db: AsyncSession, user_id: UUID, settings: NudgePrefs) -> int | None:
    return None if settings.channel == "web" else await repo.telegram_chat_id(db, user_id)


async def _append(ctx: FireContext, user_id: UUID, turn_id: str, sent: _Sent) -> None:
    """Show it in the shared thread, so a reply like "done" has context."""
    if ctx.thread is None:
        return
    await ctx.thread.append_buddy_turn(
        str(user_id), turn_id=turn_id, text=sent.text, channel=sent.channel, at=ctx.now()
    )


# --- one nudge ----------------------------------------------------------------------------


def _count_key(ctx: FireContext, user: User, now: datetime) -> str:
    day = now.astimezone(zone_of(user.timezone)).date().isoformat()
    return ctx.keys.nudge_count(str(user.id), day)


async def _count_nudge(ctx: FireContext, key: str) -> None:
    async with ctx.redis.pipeline(transaction=True) as pipe:
        pipe.incr(key)
        pipe.expire(key, COUNT_TTL_SECONDS)
        await pipe.execute()


async def _current(
    db: AsyncSession, user_id: UUID, commitment_id: UUID, due: int, *, lock: bool = False
) -> Commitment | None:
    """The commitment, if it still wants the nudge this job was queued for."""
    row = await store.get(db, user_id, commitment_id, lock=lock)
    if row is None or row.status == "done" or row.next_nudge_at is None:
        return None
    return row if score(row.next_nudge_at) == due else None


async def fire_nudge(ctx: FireContext, job: Job) -> None:
    user_id, commitment_id = UUID(str(job["user_id"])), UUID(str(job["commitment_id"]))
    due = int(job["due"])
    key = ctx.keys.nudge_sent("c", str(commitment_id), due)
    sent = await _already_sent(ctx, key)
    if sent is None:
        sent = await _send_nudge(ctx, key, user_id, commitment_id, due)
        if sent is None:
            return
    # Web first shows it, then marks it: there the turn is the only delivery.
    turn_id = f"nudge-{commitment_id}-{due}"
    if sent.channel == "web":
        await _append(ctx, user_id, turn_id, sent)
    now = ctx.now()
    async with ctx.scope() as db:
        row = await _current(db, user_id, commitment_id, due, lock=True)
        if row is not None:
            await store.mark_nudged(db, user_id, [commitment_id], now=now)
            await activity.add(
                db,
                user_id,
                at=now,
                kind="nudge",
                title=row.title,
                channel=sent.channel,
                ref_id=commitment_id,
            )
    if sent.channel != "web":
        await _append(ctx, user_id, turn_id, sent)
    log.info("nudge.sent", channel=sent.channel)


async def _send_nudge(
    ctx: FireContext, key: str, user_id: UUID, commitment_id: UUID, due: int
) -> _Sent | None:
    now = ctx.now()
    async with ctx.scope() as db:
        row = await _current(db, user_id, commitment_id, due)
        user = await repo.get_user(db, user_id)
        if row is None or user is None:
            log.info("nudge.skipped", reason="changed")
            return None
        settings = await prefs.load(db, user_id)
        chat_id = await _chat_id(db, user_id, settings)
    assert row.next_nudge_at is not None
    count_key = _count_key(ctx, user, now)
    sent_today = int(await ctx.redis.get(count_key) or 0)
    decision = decide(settings, row.next_nudge_at, now, user.timezone, sent_today)
    if isinstance(decision, Defer | Fold):
        await _postpone(ctx, user_id, commitment_id, due, decision)
        return None
    text = nudge_text(settings.tone, row.title, f"{commitment_id}:{row.nudge_count}")
    sent = await _deliver(ctx, key, chat_id, text, nudge_buttons(commitment_id), [commitment_id])
    await _count_nudge(ctx, count_key)
    return sent


async def _postpone(
    ctx: FireContext, user_id: UUID, commitment_id: UUID, due: int, decision: Defer | Fold
) -> None:
    async with ctx.scope() as db:
        if await _current(db, user_id, commitment_id, due, lock=True) is None:
            return  # the user changed it meanwhile; their change wins
        if isinstance(decision, Defer):
            await store.defer_nudge(db, user_id, commitment_id, decision.until)
        else:
            await store.fold(db, user_id, commitment_id)
    until = decision.until if isinstance(decision, Defer) else None
    await index.sync(ctx.redis, ctx.keys, user_id, [NudgeEntry(commitment_id, until)])
    log.info("nudge.postponed", reason=decision.reason, deferred=until is not None)


# --- the daily check-in -------------------------------------------------------------------


async def fire_checkin(ctx: FireContext, job: Job) -> None:
    user_id, due = UUID(str(job["user_id"])), int(job["due"])
    now = ctx.now()
    key = ctx.keys.nudge_sent("k", str(user_id), due)
    async with ctx.scope() as db:
        user = await repo.get_user(db, user_id)
        planned = await prefs.next_checkin_at(db, user_id)
        settings = await prefs.load(db, user_id)
    turn_id = f"checkin-{user_id}-{due}"
    sent = await _already_sent(ctx, key)
    if user is None or planned is None or score(planned) != due:
        if sent is not None:  # a retry that only has the chat turn left to add
            await _append(ctx, user_id, turn_id, sent)
        log.info("checkin.skipped", reason="changed")
        return
    if sent is None:
        sent = await _send_checkin(ctx, key, user, settings, planned, now)
    if sent is not None and sent.channel == "web":
        await _append(ctx, user_id, turn_id, sent)
    following = next_checkin(settings, max(now, planned), user.timezone)
    async with ctx.scope() as db:
        # Settings saved while this ran have already planned their own next check-in.
        if await prefs.next_checkin_at(db, user_id, lock=True) != planned:
            return
        await prefs.set_next_checkin(db, user_id, following)
        if sent is not None:
            await store.mark_nudged(db, user_id, sent.ids, now=now)
            await activity.add(
                db, user_id, at=now, kind="nudge", title="Daily check-in", channel=sent.channel
            )
    await index.set_checkin(ctx.redis, ctx.keys, user_id, following)
    if sent is not None and sent.channel != "web":
        await _append(ctx, user_id, turn_id, sent)


async def _send_checkin(
    ctx: FireContext, key: str, user: User, settings: NudgePrefs, planned: datetime, now: datetime
) -> _Sent | None:
    """None when it should stay silent. Quiet hours don't apply: the user picked this time."""
    tz = user.timezone
    if settings.paused_until is not None and settings.paused_until > now:
        log.info("checkin.skipped", reason="paused")
        return None
    if checkin_is_stale(planned, now, tz):
        log.info("checkin.skipped", reason="late")
        return None
    day = now.astimezone(zone_of(tz)).date()
    today, tomorrow = local_start(day, tz), local_start(day + timedelta(days=1), tz)
    async with ctx.scope() as db:
        rows = await store.list_due(
            db, user.id, today=today, before=tomorrow, limit=CHECKIN_ITEMS + 1
        )
        quiet = await store.quiet_undated(db, user.id, now=now)
        chat_id = await _chat_id(db, user.id, settings)
    due = rows[:CHECKIN_ITEMS]
    if quiet is not None and any(row.id == quiet.id for row in due):
        quiet = None
    text = checkin_text(settings.tone, due, quiet, now, tz, more=len(rows) > CHECKIN_ITEMS)
    if text is None:
        log.info("checkin.skipped", reason="nothing_to_say")
        return None
    ids = [row.id for row in due] + ([quiet.id] if quiet is not None else [])
    sent = await _deliver(ctx, key, chat_id, text, checkin_buttons(due, quiet, now=now, tz=tz), ids)
    log.info("checkin.sent", channel=sent.channel, items=len(ids))
    return sent
