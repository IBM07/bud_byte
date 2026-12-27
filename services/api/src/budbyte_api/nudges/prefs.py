"""A user's nudge settings: quiet hours, tone, channel, daily cap, check-in, pause.
Functions take a session and never commit."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api.commitments.recurrence import next_occurrence
from budbyte_api.commitments.types import CLOCK_PATTERN, RepeatRule
from budbyte_api.models import NudgeSettings

Tone = Literal["gentle", "direct", "playful"]
NudgeChannel = Literal["telegram", "web"]


class NudgePrefs(BaseModel):
    """Clock fields are "HH:MM" in the user's local time. Equal quiet times mean no quiet hours."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    quiet_start: str = Field(default="22:00", pattern=CLOCK_PATTERN)
    quiet_end: str = Field(default="08:00", pattern=CLOCK_PATTERN)
    tone: Tone = "gentle"
    channel: NudgeChannel = "telegram"
    max_per_day: int = Field(default=8, ge=1, le=20)
    checkin_enabled: bool = True
    checkin_time: str = Field(default="08:30", pattern=CLOCK_PATTERN)
    paused_until: AwareDatetime | None = None


def next_checkin(prefs: NudgePrefs, now: datetime, tz: str) -> datetime | None:
    if not prefs.checkin_enabled:
        return None
    return next_occurrence(RepeatRule(freq="daily", time=prefs.checkin_time), now, tz)


async def _row(db: AsyncSession, user_id: UUID) -> NudgeSettings | None:
    return await db.scalar(
        select(NudgeSettings)
        .where(NudgeSettings.user_id == user_id)
        .execution_options(populate_existing=True)
    )


async def load(db: AsyncSession, user_id: UUID) -> NudgePrefs:
    """The saved settings, or the defaults for a user who never saved any."""
    row = await _row(db, user_id)
    return NudgePrefs() if row is None else NudgePrefs.model_validate(row)


async def save(
    db: AsyncSession, user_id: UUID, prefs: NudgePrefs, *, tz: str, now: datetime
) -> datetime | None:
    """Replace the settings. Returns when the next check-in is due."""
    at = next_checkin(prefs, now, tz)
    values: dict[str, Any] = {**prefs.model_dump(), "next_checkin_at": at, "updated_at": now}
    await db.execute(
        pg_insert(NudgeSettings)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=[NudgeSettings.user_id], set_=values)
    )
    return at


async def ensure(db: AsyncSession, user_id: UUID, *, tz: str, now: datetime) -> datetime | None:
    """Give a user with a first to-do the default settings, so check-ins start. Returns the
    check-in time when this created the row, else None."""
    prefs = NudgePrefs()
    at = next_checkin(prefs, now, tz)
    created = await db.scalar(
        pg_insert(NudgeSettings)
        .values(user_id=user_id, **prefs.model_dump(), next_checkin_at=at)
        .on_conflict_do_nothing(index_elements=[NudgeSettings.user_id])
        .returning(NudgeSettings.user_id)
    )
    return at if created is not None else None


async def next_checkin_at(
    db: AsyncSession, user_id: UUID, *, lock: bool = False
) -> datetime | None:
    stmt = select(NudgeSettings.next_checkin_at).where(NudgeSettings.user_id == user_id)
    return await db.scalar(stmt.with_for_update() if lock else stmt)


async def set_next_checkin(db: AsyncSession, user_id: UUID, at: datetime | None) -> None:
    await db.execute(
        update(NudgeSettings).where(NudgeSettings.user_id == user_id).values(next_checkin_at=at)
    )


async def reschedule_checkin(
    db: AsyncSession, user_id: UUID, *, tz: str, now: datetime
) -> datetime | None:
    """Work out the next check-in again, e.g. after a time-zone change."""
    row = await _row(db, user_id)
    if row is None:
        return None
    at = next_checkin(NudgePrefs.model_validate(row), now, tz)
    await set_next_checkin(db, user_id, at)
    return at
