"""Paired PCs, desktop actions and grants in Postgres. Never commits.

``move`` is the only way an action changes state. It is one conditional UPDATE, so two taps,
two servers or a late report can never both win."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import ColumnElement, and_, case, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api.models import DesktopAction, DesktopGrant, Device
from budbyte_protocol.actions import (
    Action,
    Media,
    OpenApp,
    OpenFolder,
    OpenSite,
    Volume,
    tier_of,
)

Status = Literal[
    "pending",
    "approved",
    "sent",
    "running",
    "done",
    "failed",
    "unknown",
    "denied",
    "expired",
    "cancelled",
]

ASK_FOR = timedelta(minutes=10)  # how long a question waits for an answer
SEND_WITHIN = timedelta(seconds=60)  # an approval is for now, not for when the PC wakes up
START_WITHIN = timedelta(seconds=90)  # its order is void by then, so a silent PC won't start it
ANSWER_WITHIN = timedelta(minutes=10)  # after this, "I don't know if it finished"
NO_ANSWER = "no_answer"  # result_code of an order the PC never said it took

# The states each state may follow. "unknown" can still turn out well: the PC reports late.
ALLOWED: dict[str, frozenset[str]] = {
    "approved": frozenset({"pending"}),
    "denied": frozenset({"pending"}),
    "expired": frozenset({"pending", "approved"}),
    "cancelled": frozenset({"pending", "approved"}),
    "sent": frozenset({"approved"}),
    "running": frozenset({"sent"}),
    "done": frozenset({"sent", "running", "unknown"}),
    "failed": frozenset({"sent", "running", "unknown"}),
    "unknown": frozenset({"sent", "running"}),
}
FINAL = frozenset({"done", "failed", "unknown", "denied", "expired", "cancelled"})

_STAMP = {"approved": "decided_at", "denied": "decided_at", "sent": "sent_at"}


async def add_device(
    db: AsyncSession, user_id: UUID, *, name: str, public_key: str, now: datetime
) -> Device:
    row = Device(user_id=user_id, name=name, public_key=public_key, paired_at=now)
    db.add(row)
    await db.flush()
    await db.refresh(row)
    return row


async def devices(db: AsyncSession, user_id: UUID) -> list[Device]:
    """The user's PCs, first paired first."""
    stmt = select(Device).where(Device.user_id == user_id, Device.revoked_at.is_(None))
    return list(await db.scalars(stmt.order_by(Device.paired_at, Device.id)))


async def active_device(db: AsyncSession, device_id: UUID) -> Device | None:
    """For the connection itself, which knows no user yet."""
    stmt = select(Device).where(Device.id == device_id, Device.revoked_at.is_(None))
    return await db.scalar(stmt)


async def _change_device(
    db: AsyncSession, user_id: UUID, device_id: UUID, **values: Any
) -> Device | None:
    stmt = (
        update(Device)
        .where(Device.id == device_id, Device.user_id == user_id, Device.revoked_at.is_(None))
        .values(**values)
        .returning(Device)
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt)


async def set_paused(
    db: AsyncSession, user_id: UUID, device_id: UUID, paused: bool
) -> Device | None:
    return await _change_device(db, user_id, device_id, paused=paused)


async def seen(
    db: AsyncSession,
    user_id: UUID,
    device_id: UUID,
    now: datetime,
    catalog: dict[str, Any] | None = None,
) -> None:
    values: dict[str, Any] = {"last_seen_at": now}
    if catalog is not None:
        values["catalog"] = catalog
    await _change_device(db, user_id, device_id, **values)


async def revoke(db: AsyncSession, user_id: UUID, device_id: UUID, now: datetime) -> bool:
    """Unpair. Its history stays; its permissions and anything still waiting do not."""
    if await _change_device(db, user_id, device_id, revoked_at=now) is None:
        return False
    await db.execute(delete(DesktopGrant).where(DesktopGrant.device_id == device_id))
    await db.execute(
        update(DesktopAction)
        .where(
            DesktopAction.device_id == device_id,
            DesktopAction.status.in_(ALLOWED["cancelled"]),
        )
        .values(status="cancelled", finished_at=now)
    )
    return True


async def create(
    db: AsyncSession,
    user_id: UUID,
    device_id: UUID,
    *,
    action: Action,
    summary: str,
    detail: str,
    reason: str,
    channel: str,
    now: datetime,
    chat_id: int | None = None,
    action_id: UUID | None = None,
) -> DesktopAction:
    row = DesktopAction(
        id=action_id or uuid4(),
        user_id=user_id,
        device_id=device_id,
        kind=action.kind,
        args=action.model_dump(mode="json"),
        summary=summary,
        detail=detail,
        reason=reason,
        tier=tier_of(action),
        status="pending",
        channel=channel,
        chat_id=chat_id,
        requested_at=now,
        expires_at=now + ASK_FOR,
    )
    db.add(row)
    await db.flush()
    return row


async def get(db: AsyncSession, user_id: UUID, action_id: UUID) -> DesktopAction | None:
    stmt = select(DesktopAction).where(
        DesktopAction.id == action_id, DesktopAction.user_id == user_id
    )
    return await db.scalar(stmt)


def _in_time(to: Status, now: datetime) -> ColumnElement[bool] | None:
    if to == "approved":
        return DesktopAction.expires_at > now
    if to == "sent":
        return DesktopAction.decided_at > now - SEND_WITHIN
    return None


async def move(
    db: AsyncSession,
    action_id: UUID,
    *,
    user_id: UUID,
    to: Status,
    now: datetime,
    result_code: str | None = None,
) -> DesktopAction | None:
    """The changed action, or None: it was somebody else's, already answered, or too late."""
    values: dict[str, Any] = {"status": to}
    if to in _STAMP:
        values[_STAMP[to]] = now
    if to in FINAL:
        values["finished_at"] = now
    if result_code is not None:
        values["result_code"] = result_code
    where = [
        DesktopAction.id == action_id,
        DesktopAction.user_id == user_id,
        DesktopAction.status.in_(ALLOWED[to]),
    ]
    in_time = _in_time(to, now)
    if in_time is not None:
        where.append(in_time)
    stmt = (
        update(DesktopAction)
        .where(*where)
        .values(**values)
        .returning(DesktopAction)
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt)


async def set_message(db: AsyncSession, action_id: UUID, message_id: int) -> None:
    """Where the question is on Telegram, so its answer can replace it."""
    await db.execute(
        update(DesktopAction).where(DesktopAction.id == action_id).values(message_id=message_id)
    )


async def pending(db: AsyncSession, user_id: UUID, now: datetime) -> list[DesktopAction]:
    stmt = select(DesktopAction).where(
        DesktopAction.user_id == user_id,
        DesktopAction.status == "pending",
        DesktopAction.expires_at > now,
    )
    return list(await db.scalars(stmt.order_by(DesktopAction.requested_at)))


async def sendable(db: AsyncSession, device_id: UUID, now: datetime) -> list[DesktopAction]:
    """Approved moments ago, for a PC that is still paired and not paused."""
    stmt = (
        select(DesktopAction)
        .join(Device, Device.id == DesktopAction.device_id)
        .where(
            DesktopAction.device_id == device_id,
            DesktopAction.status == "approved",
            DesktopAction.decided_at > now - SEND_WITHIN,
            Device.revoked_at.is_(None),
            Device.paused.is_(False),
        )
        .order_by(DesktopAction.decided_at)
    )
    return list(await db.scalars(stmt))


async def expire_old(db: AsyncSession, user_id: UUID, now: datetime) -> Sequence[DesktopAction]:
    """Close what time has decided. Returns it, so the user can be told."""
    too_late = or_(
        and_(DesktopAction.status == "pending", DesktopAction.expires_at <= now),
        and_(DesktopAction.status == "approved", DesktopAction.decided_at <= now - SEND_WITHIN),
    )
    not_taken = and_(DesktopAction.status == "sent", DesktopAction.sent_at <= now - START_WITHIN)
    silent = and_(DesktopAction.status == "running", DesktopAction.sent_at <= now - ANSWER_WITHIN)
    closed: list[DesktopAction] = []
    cases: tuple[tuple[Status, str | None, ColumnElement[bool]], ...] = (
        ("expired", None, too_late),
        ("unknown", NO_ANSWER, not_taken),
        ("unknown", None, silent),
    )
    for to, code, when in cases:
        stmt = (
            update(DesktopAction)
            .where(DesktopAction.user_id == user_id, when)
            .values(status=to, finished_at=now, result_code=code)
            .returning(DesktopAction)
            .execution_options(populate_existing=True)
        )
        closed.extend(await db.scalars(stmt))
    return closed


def _deadline() -> ColumnElement[datetime]:
    """When time decides an open action; ``expire_old`` closes it from then on."""
    return case(
        (DesktopAction.status == "pending", DesktopAction.expires_at),
        (DesktopAction.status == "approved", DesktopAction.decided_at + SEND_WITHIN),
        (DesktopAction.status == "sent", DesktopAction.sent_at + START_WITHIN),
        else_=DesktopAction.sent_at + ANSWER_WITHIN,
    )


async def deadlines(db: AsyncSession, user_id: UUID | None = None) -> dict[UUID, datetime]:
    """Each user's next deadline, for one user or for all."""
    stmt = (
        select(DesktopAction.user_id, func.min(_deadline()))
        .where(DesktopAction.status.in_(("pending", "approved", "sent", "running")))
        .group_by(DesktopAction.user_id)
    )
    if user_id is not None:
        stmt = stmt.where(DesktopAction.user_id == user_id)
    return {owner: at for owner, at in (await db.execute(stmt)).all()}


def target_of(action: Action) -> str:
    """What a grant is tied to: this app, folder or site, or this one use of a control."""
    if isinstance(action, OpenApp | OpenFolder | OpenSite):
        return action.name
    return action.op if isinstance(action, Volume | Media) else ""


async def grant(db: AsyncSession, user_id: UUID, device_id: UUID, action: Action) -> None:
    await db.execute(
        insert(DesktopGrant)
        .values(user_id=user_id, device_id=device_id, kind=action.kind, target=target_of(action))
        .on_conflict_do_nothing()
    )


async def granted(db: AsyncSession, user_id: UUID, device_id: UUID, action: Action) -> bool:
    found = await db.get(DesktopGrant, (user_id, device_id, action.kind, target_of(action)))
    return found is not None


async def always_allowed(db: AsyncSession, user_id: UUID) -> list[DesktopGrant]:
    stmt = select(DesktopGrant).where(DesktopGrant.user_id == user_id)
    return list(await db.scalars(stmt.order_by(DesktopGrant.created_at, DesktopGrant.kind)))


async def ungrant(db: AsyncSession, user_id: UUID, device_id: UUID) -> None:
    await db.execute(
        delete(DesktopGrant).where(
            DesktopGrant.user_id == user_id, DesktopGrant.device_id == device_id
        )
    )
