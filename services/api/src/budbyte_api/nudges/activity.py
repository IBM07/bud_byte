"""The activity log: what BudByte did, for the Activity screen. Never commits."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api.memory.store import encode_cursor
from budbyte_api.models import Activity


async def add(
    db: AsyncSession,
    user_id: UUID,
    *,
    at: datetime,
    kind: str,
    title: str,
    channel: str,
    detail: str | None = None,
    ref_id: UUID | None = None,
    outcome: str | None = None,
    tier: int | None = None,
) -> None:
    db.add(
        Activity(
            user_id=user_id,
            at=at,
            kind=kind,
            title=title,
            detail=detail,
            channel=channel,
            ref_id=ref_id,
            outcome=outcome,
            tier=tier,
        )
    )
    await db.flush()


async def page(
    db: AsyncSession, user_id: UUID, *, limit: int, after: tuple[datetime, UUID] | None
) -> tuple[list[Activity], str | None]:
    """Newest first, and the cursor for the next page."""
    stmt = select(Activity).where(Activity.user_id == user_id)
    if after is not None:
        stmt = stmt.where(tuple_(Activity.at, Activity.id) < after)
    found = await db.scalars(stmt.order_by(Activity.at.desc(), Activity.id.desc()).limit(limit + 1))
    rows = list(found)
    kept = rows[:limit]
    more = len(rows) > limit
    return kept, encode_cursor(kept[-1].at, kept[-1].id) if more else None


async def set_outcome(db: AsyncSession, user_id: UUID, ref_id: UUID, outcome: str) -> None:
    """How the latest nudge about ``ref_id`` ended. Does nothing if there was none."""
    latest = (
        select(Activity.id)
        .where(Activity.user_id == user_id, Activity.ref_id == ref_id, Activity.kind == "nudge")
        .order_by(Activity.at.desc())
        .limit(1)
        .scalar_subquery()
    )
    await db.execute(update(Activity).where(Activity.id == latest).values(outcome=outcome))
