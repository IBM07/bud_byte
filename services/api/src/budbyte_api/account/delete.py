"""Deleting an account for good (ADR 0010).

Order matters: the chat first, then the user row (every table with user data goes with it),
then what is left in Redis. If it stops halfway the account still exists, so asking again
finishes the job."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Any
from uuid import UUID

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api.chat.service import ChatService
from budbyte_api.desktop import presence
from budbyte_api.models import Commitment, Device, Identity, MagicLink, User
from budbyte_api.redis_keys import RedisKeys

log = structlog.get_logger()

PHRASE = "delete my account"
SCAN_COUNT = 500


def is_phrase(text: str) -> bool:
    return " ".join(text.split()).strip(" .!\"'").lower() == PHRASE


async def _delete_rows(db: AsyncSession, user_id: UUID) -> tuple[set[str], list[UUID]]:
    """Delete the user and everything that belongs to them. Returns the ids Redis keys may
    still carry, and the PCs to disconnect."""
    ids = {str(user_id)}
    ids |= {
        str(i) for i in await db.scalars(select(Commitment.id).where(Commitment.user_id == user_id))
    }
    for identity in await db.scalars(select(Identity).where(Identity.user_id == user_id)):
        ids.add(identity.subject)
        if identity.kind == "email":  # the one table that knows people only by address
            await db.execute(delete(MagicLink).where(MagicLink.email == identity.subject))
    pcs = list(await db.scalars(select(Device.id).where(Device.user_id == user_id)))
    ids |= {str(pc) for pc in pcs}
    await db.execute(delete(User).where(User.id == user_id))
    return ids, pcs


async def _clear_redis(redis: Redis, keys: RedisKeys, user_id: UUID, ids: set[str]) -> None:
    """Remove what is stored under any of these ids. All of it also expires by itself within two
    days, and the due index is rebuilt daily, so a failure here is only logged."""
    r: Any = redis
    keep = {keys.account_deleted(str(user_id)), keys.turn_lock(str(user_id))}
    try:
        members: list[str] = await r.zrange(keys.nudge_due(), 0, -1)
        planned = [m for m in members if m.split(":")[1:2] == [str(user_id)]]
        if planned:
            await r.zrem(keys.nudge_due(), *planned)
        found = [
            key
            async for key in r.scan_iter(match=f"{keys.prefix}*", count=SCAN_COUNT)
            if key not in keep and ids & set(key.removeprefix(keys.prefix).split(":"))
        ]
        if found:
            await r.delete(*found)
    except (RedisError, OSError) as exc:
        log.warning("account.redis_cleanup_failed", error=type(exc).__name__)


async def _disconnect(redis: Redis, keys: RedisKeys, pcs: list[UUID]) -> None:
    """Their rows are gone, so whoever holds their line closes it. If this fails a PC stays
    connected for a while, but nothing can be asked of it any more."""
    try:
        for pc in pcs:
            await presence.wake(redis, keys, pc)
    except (RedisError, OSError) as exc:
        log.warning("account.disconnect_failed", error=type(exc).__name__)


async def delete_account(
    chat: ChatService,
    scope: Callable[[], AbstractAsyncContextManager[AsyncSession]],
    redis: Redis,
    keys: RedisKeys,
    user_id: UUID,
) -> None:
    """Raises ``TurnBusy``, with nothing deleted, while a reply is being written."""
    ids: set[str] = set()
    pcs: list[UUID] = []

    async def rows() -> None:
        async with scope() as db:
            found, computers = await _delete_rows(db, user_id)
        ids.update(found)
        pcs.extend(computers)

    ids.update(await chat.erase(str(user_id), rows))
    await _disconnect(redis, keys, pcs)
    await _clear_redis(redis, keys, user_id, ids)
    log.info("account.deleted")
