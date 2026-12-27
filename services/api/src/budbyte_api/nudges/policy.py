"""Whether a due nudge goes out now, waits, or joins the next check-in. Pure."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta

from budbyte_api.commitments.recurrence import local_start, next_occurrence
from budbyte_api.commitments.types import RepeatRule
from budbyte_api.nudges.prefs import NudgePrefs
from budbyte_api.timezones import zone_of

LATE_AFTER = timedelta(hours=2)


@dataclass(frozen=True, slots=True)
class Send:
    pass


@dataclass(frozen=True, slots=True)
class Defer:
    until: datetime
    reason: str


@dataclass(frozen=True, slots=True)
class Fold:
    """Say it in the next check-in instead."""

    reason: str


Decision = Send | Defer | Fold


def quiet_until(prefs: NudgePrefs, now: datetime, tz: str) -> datetime | None:
    """When the current quiet hours end, or None outside them. They may cross midnight."""
    start, end = time.fromisoformat(prefs.quiet_start), time.fromisoformat(prefs.quiet_end)
    clock = now.astimezone(zone_of(tz)).time()
    same_day = start <= end
    quiet = start <= clock < end if same_day else clock >= start or clock < end
    if not quiet:
        return None
    return next_occurrence(RepeatRule(freq="daily", time=prefs.quiet_end), now, tz)


def decide(prefs: NudgePrefs, due: datetime, now: datetime, tz: str, sent_today: int) -> Decision:
    """With check-ins off nothing can be folded into one, so a nudge waits (or goes out late)
    rather than getting lost."""
    if prefs.paused_until is not None and prefs.paused_until > now:
        return Fold("paused") if prefs.checkin_enabled else Defer(prefs.paused_until, "paused")
    if now - due > LATE_AFTER and prefs.checkin_enabled:
        return Fold("late")
    quiet = quiet_until(prefs, now, tz)
    if quiet is not None:
        return Defer(quiet, "quiet_hours")
    if sent_today >= prefs.max_per_day:
        if prefs.checkin_enabled:
            return Fold("daily_cap")
        tomorrow = now.astimezone(zone_of(tz)).date() + timedelta(days=1)
        return Defer(local_start(tomorrow, tz), "daily_cap")
    return Send()


def checkin_is_stale(due: datetime, now: datetime, tz: str) -> bool:
    """A check-in is for one morning: too late, or another day already, and it is skipped."""
    zone = zone_of(tz)
    return now - due > 2 * LATE_AFTER or now.astimezone(zone).date() != due.astimezone(zone).date()
