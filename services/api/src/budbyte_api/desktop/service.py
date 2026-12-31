"""Requests for a PC as whole operations: one transaction, then a wake for its connection."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api.desktop import policy, presence, replies, store, tell
from budbyte_api.models import DesktopAction, Device, User
from budbyte_api.nudges import activity, index
from budbyte_api.redis_keys import RedisKeys
from budbyte_protocol.actions import Action, parse_action, tier_of

SessionScope = Callable[[], AbstractAsyncContextManager[AsyncSession]]
Channel = Literal["telegram", "web"]
RefusedCode = Literal["not_available", "removed", "paused", "offline", "too_many"]
DecisionStatus = Literal[
    "approved", "denied", "already", "expired", "gone", "removed", "paused", "offline"
]


@dataclass(frozen=True, slots=True)
class Asked:
    action: DesktopAction
    text: str


@dataclass(frozen=True, slots=True)
class Started:
    action: DesktopAction


@dataclass(frozen=True, slots=True)
class Refused:
    code: RefusedCode
    text: str


@dataclass(frozen=True, slots=True)
class Decision:
    status: DecisionStatus
    text: str
    action: DesktopAction | None = None


@dataclass(frozen=True, slots=True)
class DesktopService:
    scope: SessionScope  # opens a session and commits on success
    redis: Any
    keys: RedisKeys
    access: policy.Access
    now: Callable[[], datetime]

    async def request(
        self,
        user: User,
        device: Device,
        action: Action,
        *,
        channel: Channel,
        reason: str,
        chat_id: int | None,
    ) -> Asked | Started | Refused:
        if not policy.may_use(self.access, user):
            return Refused("not_available", replies.not_available())
        async with self.scope() as db:
            current = await store.active_device(db, device.id)
        blocked = await self._blocked(user.id, current)
        if blocked is not None:
            return blocked
        if not await policy.within_limit(self.redis, self.keys, user.id):
            return Refused("too_many", replies.too_many())
        now = self.now()
        async with self.scope() as db:
            row = await store.create(
                db,
                user.id,
                device.id,
                action=action,
                summary=replies.summary(action, device.name),
                detail=replies.detail(action),
                reason=reason,
                channel=channel,
                now=now,
                chat_id=chat_id,
            )
            tier = tier_of(action)
            free = tier == 0 or (tier == 1 and await store.granted(db, user.id, device.id, action))
            started = (
                await store.move(db, row.id, user_id=user.id, to="approved", now=now)
                if free
                else None
            )
        deadline = row.expires_at if started is None else now + store.SEND_WITHIN
        await index.desktop_deadline(self.redis, self.keys, user.id, deadline)
        if started is None:
            return Asked(row, replies.ask(row))
        await presence.wake(self.redis, self.keys, device.id)
        return Started(started)

    async def _blocked(self, user_id: UUID, device: Device | None) -> Refused | None:
        """Why this PC can't act right now, if it can't."""
        if device is None or device.user_id != user_id:
            return Refused("removed", replies.removed())
        if device.paused:
            return Refused("paused", replies.paused(device.name))
        if not await presence.online(self.redis, self.keys, [device.id]):
            return Refused("offline", replies.offline(device.name))
        return None

    async def decide(
        self, user_id: UUID, action_id: UUID, *, approve: bool, always: bool, via: Channel
    ) -> Decision:
        now = self.now()
        async with self.scope() as db:
            asked = await store.get(db, user_id, action_id)
            if asked is None:
                return Decision("gone", replies.gone())
            if asked.status != "pending":
                late = asked.status == "expired"
                text = replies.expired() if late else replies.already()
                return Decision("expired" if late else "already", text, asked)
            if asked.expires_at <= now:
                return Decision("expired", replies.expired(), asked)
            if not approve:
                row = await store.move(db, action_id, user_id=user_id, to="denied", now=now)
                if row is None:
                    return Decision("already", replies.already(), asked)
                await self._log(db, row, outcome="denied", channel=via)
                return Decision("denied", replies.denied(row), row)
            device = await store.active_device(db, asked.device_id)
            blocked = await self._blocked(user_id, device)
            if blocked is not None:  # the question stays open for another try
                assert blocked.code in ("removed", "paused", "offline")
                return Decision(blocked.code, blocked.text, asked)
            row = await store.move(db, action_id, user_id=user_id, to="approved", now=now)
            if row is None:
                return Decision("already", replies.already(), asked)
            if always and row.tier == 1:
                action = parse_action({**row.args, "kind": row.kind})
                await store.grant(db, user_id, row.device_id, action)
        await index.desktop_deadline(self.redis, self.keys, user_id, now + store.SEND_WITHIN)
        await presence.wake(self.redis, self.keys, row.device_id)
        return Decision("approved", replies.approved(row), row)

    async def _log(
        self, db: AsyncSession, row: DesktopAction, *, outcome: str | None, channel: str
    ) -> None:
        await activity.add(
            db,
            row.user_id,
            at=self.now(),
            kind="approval",
            title=row.summary,
            channel=channel,
            ref_id=row.id,
            outcome=outcome,
            tier=row.tier,
        )

    async def overdue(self, user_id: UUID) -> Sequence[DesktopAction]:
        """Close what nobody answered or picked up in time, and tell the user about each."""
        async with self.scope() as db:
            closed = await store.expire_old(db, user_id, self.now())
            for row in closed:
                outcome = "expired" if row.status == "expired" else None
                await self._log(db, row, outcome=outcome, channel=row.channel)
            following = (await store.deadlines(db, user_id)).get(user_id)
        for row in closed:
            # A question that ran out is only crossed out. What was approved and did not
            # happen is news.
            fresh = row.decided_at is not None
            await tell.later(self.redis, self.keys, row, replies.overdue(row), fresh=fresh)
        if following is not None:
            await index.desktop_deadline(self.redis, self.keys, user_id, following)
        return closed

    async def add_device(self, user_id: UUID, *, name: str, public_key: str) -> Device:
        async with self.scope() as db:
            return await store.add_device(
                db, user_id, name=name, public_key=public_key, now=self.now()
            )

    async def set_paused(self, user_id: UUID, device_id: UUID, paused: bool) -> Device | None:
        async with self.scope() as db:
            row = await store.set_paused(db, user_id, device_id, paused)
        if row is not None:
            await presence.wake(self.redis, self.keys, device_id)
        return row

    async def remove(self, user_id: UUID, device_id: UUID) -> bool:
        async with self.scope() as db:
            gone = await store.revoke(db, user_id, device_id, self.now())
        if gone:
            await presence.set_offline(self.redis, self.keys, device_id)
            await presence.wake(self.redis, self.keys, device_id)
        return gone
