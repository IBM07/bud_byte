"""The activity log: what BudByte did, for the Activity screen. Never commits."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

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
        )
    )
    await db.flush()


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
