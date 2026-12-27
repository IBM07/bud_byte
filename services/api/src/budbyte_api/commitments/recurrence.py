"""When a repeating commitment is next due. Pure."""

from __future__ import annotations

import calendar
from datetime import UTC, date, datetime, time, timedelta

from budbyte_api.commitments.types import RepeatRule
from budbyte_api.timezones import zone_of

# Monthly is the sparsest rule: 62 days always contain one of every rule's dates.
_HORIZON_DAYS = 62


def local_start(day: date, tz: str) -> datetime:
    """Local midnight of ``day`` as UTC: how a date-only due date is stored."""
    return datetime.combine(day, time(), zone_of(tz)).astimezone(UTC)


def _matches(rule: RepeatRule, day: date) -> bool:
    if rule.freq == "daily":
        return True
    if rule.freq == "weekdays":
        return day.weekday() < 5
    if rule.freq == "weekly":
        return day.weekday() in (rule.days or [])
    last = calendar.monthrange(day.year, day.month)[1]
    return day.day == min(rule.day_of_month or 1, last)


def next_occurrence(rule: RepeatRule, after: datetime, tz: str) -> datetime:
    """The first occurrence strictly after ``after``, in UTC. The wall-clock time stays the
    same across daylight-saving changes."""
    zone = zone_of(tz)
    clock = time.fromisoformat(rule.time) if rule.time else time()
    first = after.astimezone(zone).date()
    for offset in range(_HORIZON_DAYS + 1):
        day = first + timedelta(days=offset)
        if not _matches(rule, day):
            continue
        # Compare in UTC: two datetimes in the same zone would compare by wall clock.
        at = datetime.combine(day, clock, zone).astimezone(UTC)
        if at > after:
            return at
    raise AssertionError("a valid repeat rule always has a next occurrence")
