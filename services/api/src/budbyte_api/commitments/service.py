"""Commitment changes as whole operations: one transaction, then the due index.

Everything that changes a commitment outside a route's own session goes through here, so no
caller can forget the index."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api import repo
from budbyte_api.commitments import store
from budbyte_api.commitments.types import NewCommitment, NudgeEntry
from budbyte_api.memory.store import encode_cursor
from budbyte_api.models import Commitment
from budbyte_api.nudges import index, prefs
from budbyte_api.nudges.prefs import NudgePrefs
from budbyte_api.redis_keys import RedisKeys

SessionScope = Callable[[], AbstractAsyncContextManager[AsyncSession]]


@dataclass(frozen=True, slots=True)
class CommitmentService:
    scope: SessionScope  # opens a session and commits on success
    redis: Redis
    keys: RedisKeys
    now: Callable[[], datetime]

    async def _sync(self, user_id: UUID, *rows: Commitment | None) -> None:
        entries = [store.entry(r) for r in rows if r is not None]
        await index.sync(self.redis, self.keys, user_id, entries)

    async def add(self, user_id: UUID, new: NewCommitment, *, tz: str) -> tuple[Commitment, bool]:
        now = self.now()
        async with self.scope() as db:
            row, created = await store.create(db, user_id, new, now=now)
            checkin = await prefs.ensure(db, user_id, tz=tz, now=now)
        await self._sync(user_id, row)
        if checkin is not None:
            await index.set_checkin(self.redis, self.keys, user_id, checkin)
        return row, created

    async def unfinished(self, user_id: UUID, *, limit: int) -> list[Commitment]:
        async with self.scope() as db:
            return await store.list_unfinished(db, user_id, limit=limit)

    async def page(
        self, user_id: UUID, *, done: bool, limit: int, after: tuple[datetime, UUID] | None
    ) -> tuple[list[Commitment], str | None]:
        async with self.scope() as db:
            rows, last = await store.page(db, user_id, done=done, limit=limit, after=after)
        return rows, encode_cursor(*last) if last is not None else None

    async def zone_unconfirmed(self, user_id: UUID) -> bool:
        """Times are read as UTC until the user's time zone is known."""
        async with self.scope() as db:
            user = await repo.get_user(db, user_id)
        return user is not None and not user.timezone_confirmed

    async def nudge_prefs(self, user_id: UUID) -> NudgePrefs:
        async with self.scope() as db:
            return await prefs.load(db, user_id)

    async def update(
        self, user_id: UUID, commitment_id: UUID, changes: dict[str, Any], *, tz: str | None = None
    ) -> Commitment | None:
        async with self.scope() as db:
            row = await store.update(db, user_id, commitment_id, changes, now=self.now(), tz=tz)
        await self._sync(user_id, row)
        return row

    async def snooze(
        self, user_id: UUID, commitment_id: UUID, until: datetime
    ) -> Commitment | None:
        async with self.scope() as db:
            row = await store.snooze(db, user_id, commitment_id, until, now=self.now())
        await self._sync(user_id, row)
        return row

    async def complete(
        self, user_id: UUID, commitment_id: UUID, *, tz: str
    ) -> tuple[Commitment, Commitment | None] | None:
        async with self.scope() as db:
            done = await store.complete(db, user_id, commitment_id, now=self.now(), tz=tz)
        if done is not None:
            await self._sync(user_id, *done)
        return done

    async def reopen(self, user_id: UUID, commitment_id: UUID) -> Commitment | None:
        async with self.scope() as db:
            got = await store.reopen(db, user_id, commitment_id, now=self.now())
        if got is None:
            return None
        row, removed = got
        await self._sync(user_id, row)
        if removed is not None:
            await index.sync(self.redis, self.keys, user_id, [NudgeEntry(removed, None)])
        return row

    async def remove(self, user_id: UUID, commitment_id: UUID) -> bool:
        async with self.scope() as db:
            gone = await store.remove(db, user_id, commitment_id)
        await index.sync(self.redis, self.keys, user_id, [NudgeEntry(commitment_id, None)])
        return gone
