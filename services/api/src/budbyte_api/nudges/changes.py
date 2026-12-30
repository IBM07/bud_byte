"""Settings changes that also move to-dos or check-ins. The web routes and the Telegram
commands both go through here, so neither can forget a step. Functions never commit; after the
commit the caller passes the result to ``apply``."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api import repo
from budbyte_api.commitments import store
from budbyte_api.commitments.types import NudgeEntry
from budbyte_api.nudges import index, prefs
from budbyte_api.nudges.prefs import NudgePrefs
from budbyte_api.redis_keys import RedisKeys


@dataclass(frozen=True, slots=True)
class IndexChange:
    """What the due index must hold once the transaction is committed."""

    checkin: datetime | None
    released: Sequence[NudgeEntry] = ()


async def apply(redis: Redis, keys: RedisKeys, user_id: UUID, change: IndexChange) -> None:
    await index.set_checkin(redis, keys, user_id, change.checkin)
    await index.sync(redis, keys, user_id, change.released)


async def save_prefs(
    db: AsyncSession, user_id: UUID, new: NudgePrefs, *, tz: str, now: datetime
) -> IndexChange:
    """Replace the settings. Nudges the old ones held back are decided again with the new ones."""
    old = await prefs.load(db, user_id)
    at = await prefs.save(db, user_id, new, tz=tz, now=now)
    released: list[NudgeEntry] = []
    since = missed_since(old, new, now)
    if since is not None or holds_less(old, new, now):
        released = await store.release_held(db, user_id, now=now, missed_since=since)
    return IndexChange(at, released)


def _paused(p: NudgePrefs, now: datetime) -> bool:
    return p.paused_until is not None and p.paused_until > now


def missed_since(old: NudgePrefs, new: NudgePrefs, now: datetime) -> datetime | None:
    """From when on a nudge left to the next check-in must be decided again, if at all."""
    if old.checkin_enabled and not new.checkin_enabled:
        return now - timedelta(days=2)  # no check-in comes any more; the last one may be skipped
    if old.paused_until is not None and _paused(old, now) and not _paused(new, now):
        # A pause ends at the next midnight, so an ended one began on the day before that.
        return old.paused_until - timedelta(days=1)
    return None


def holds_less(old: NudgePrefs, new: NudgePrefs, now: datetime) -> bool:
    """Whether a nudge the old settings held back may be due earlier under the new ones."""
    if _paused(new, now):
        # Only without check-ins does a pause hold nudges back, until the end it had then.
        return (
            not new.checkin_enabled
            and old.paused_until is not None
            and new.paused_until is not None
            and new.paused_until < old.paused_until
        )
    return _holding(old, now) != _holding(new, now)


def _holding(p: NudgePrefs, now: datetime) -> tuple[object, ...]:
    """The settings that can hold a nudge back."""
    return p.quiet_start, p.quiet_end, p.max_per_day, _paused(p, now)


async def change_timezone(
    db: AsyncSession, user_id: UUID, *, seen: str, new: str, now: datetime
) -> IndexChange | None:
    """Save and confirm the zone, keeping date-only to-dos on their dates and check-ins at
    their local time. ``seen`` is the zone the caller read. None: the index stays as it is."""
    old = await repo.lock_timezone(db, user_id) if new != seen else seen
    change = None
    if new != old:
        await store.rebase_dates(db, user_id, old_tz=old, new_tz=new, now=now)
        at = await prefs.reschedule_checkin(db, user_id, tz=new, now=now)
        # Quiet hours end at another moment now. While paused, nothing goes out anyway.
        paused = _paused(await prefs.load(db, user_id), now)
        released = [] if paused else await store.release_held(db, user_id, now=now)
        change = IndexChange(at, released) if at is not None or released else None
    await repo.set_timezone(db, user_id=user_id, timezone=new)
    return change
