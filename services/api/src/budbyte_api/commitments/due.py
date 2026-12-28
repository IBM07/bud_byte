"""Turning what a model read out of a message ("friday", "14:00") into a due time. Pure.

The model only copies dates from a calendar it is shown; all arithmetic happens here."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator

from budbyte_api.commitments.recurrence import local_start, next_occurrence
from budbyte_api.commitments.types import DueKind, Freq, RepeatRule
from budbyte_api.timezones import zone_of

MAX_MINUTES = 60 * 24 * 366
CALENDAR_DAYS = 14


class RepeatIn(BaseModel):
    freq: Freq
    days: list[int] | None = None
    day_of_month: int | None = None


class DueIn(BaseModel):
    """The timing fields shared by both extraction prompts. Lenient: a malformed value is
    dropped, because a to-do without a date is better than no to-do."""

    date: str | None = None
    time: str | None = None
    in_minutes: int | None = None
    repeat: RepeatIn | None = Field(default=None)

    @field_validator("date", mode="before")
    @classmethod
    def _date(cls, value: Any) -> str | None:
        try:
            return date.fromisoformat(str(value)).isoformat()
        except ValueError:
            return None

    @field_validator("time", mode="before")
    @classmethod
    def _time(cls, value: Any) -> str | None:
        text = str(value).strip()
        try:
            return time.fromisoformat(f"0{text}" if text[1:2] == ":" else text).strftime("%H:%M")
        except ValueError:
            return None

    @field_validator("in_minutes", mode="before")
    @classmethod
    def _minutes(cls, value: Any) -> int | None:
        return value if isinstance(value, int) and 0 < value <= MAX_MINUTES else None

    @field_validator("repeat", mode="before")
    @classmethod
    def _repeat(cls, value: Any) -> Any:
        try:
            return RepeatIn.model_validate(value) if value is not None else None
        except ValidationError:
            return None


@dataclass(frozen=True, slots=True)
class Due:
    at: datetime | None
    kind: DueKind
    rule: RepeatRule | None = None

    def changes(self) -> dict[str, Any]:
        return {"due_at": self.at, "due_kind": self.kind}


def calendar_text(today: date) -> str:
    """ "Thu 2026-01-01 (today), Fri 2026-01-02 (tomorrow), ..." for the prompts."""
    names = {0: " (today)", 1: " (tomorrow)"}
    days = (today + timedelta(days=i) for i in range(CALENDAR_DAYS))
    return ", ".join(f"{d:%a} {d.isoformat()}{names.get(i, '')}" for i, d in enumerate(days))


_NEXT_WEEK = re.compile(r"\bnext week\b", re.IGNORECASE)
_THIS_WEEKEND = re.compile(r"\bthis weekend\b", re.IGNORECASE)
_WEEKEND_DAY = re.compile(r"\b(?:satur|sun)day\b", re.IGNORECASE)


def week_hint(text: str, today: date) -> str:
    """The date behind "next week" or "this weekend", only when the message says it. Small
    models left the date out, and a rule in the shared prompt would touch every message."""
    hints: list[str] = []
    if _NEXT_WEEK.search(text):
        monday = today + timedelta(days=7 - today.weekday())
        hints.append(f'"next week" with no day named is Monday {monday.isoformat()}')
    if _THIS_WEEKEND.search(text) and not _WEEKEND_DAY.search(text):
        saturday = today + timedelta(days=max(0, 5 - today.weekday()))
        if today.weekday() == 6:
            saturday = today  # Sunday: what is left of it
        hints.append(f'"this weekend" is {saturday:%A} {saturday.isoformat()}')
    return "; ".join(hints)


def _rule(repeat: RepeatIn, clock: str | None, day: date) -> RepeatRule | None:
    """``day`` fills in what the user left out ("every week", "monthly")."""
    values: dict[str, Any] = {"freq": repeat.freq, "time": clock}
    if repeat.freq == "weekly":
        values["days"] = repeat.days or [day.weekday()]
    if repeat.freq == "monthly":
        values["day_of_month"] = repeat.day_of_month or day.day
    try:
        return RepeatRule.model_validate(values)
    except ValidationError:
        return None


def resolve(item: DueIn, now: datetime, tz: str) -> Due:
    """When a new to-do is due. A time with no day means the next time the clock says so."""
    zone = zone_of(tz)
    if item.in_minutes is not None and item.repeat is None:
        return Due((now + timedelta(minutes=item.in_minutes)).astimezone(UTC), "datetime")
    today = now.astimezone(zone).date()
    day = date.fromisoformat(item.date) if item.date else None
    if item.repeat is not None:
        rule = _rule(item.repeat, item.time, day or today)
        if rule is not None:
            # From just before the named day, so that day itself counts.
            after = now
            if day is not None and (day > today or (day == today and rule.time is None)):
                after = local_start(day, tz) - timedelta(seconds=1)
            return Due(next_occurrence(rule, after, tz), "datetime" if rule.time else "date", rule)
    if item.time is None:
        return Due(local_start(day, tz), "date") if day else Due(None, "none")
    clock = time.fromisoformat(item.time)
    at = datetime.combine(day or today, clock, zone).astimezone(UTC)
    if day is None and at <= now:
        at = datetime.combine(today + timedelta(days=1), clock, zone).astimezone(UTC)
    return Due(at, "datetime")


def resolve_move(item: DueIn, current: Due, now: datetime, tz: str) -> Due | None:
    """A new due time for an existing to-do, keeping the half the user did not mention: "move
    it to Friday" keeps the time, "make it 5pm" keeps the day, "make it weekly" keeps both. None
    when nothing usable was said."""
    if item.date is None and item.time is None and item.in_minutes is None and item.repeat is None:
        return None
    zone = zone_of(tz)
    local = current.at.astimezone(zone) if current.at else None
    fill: dict[str, Any] = {}
    if (item.in_minutes is None or item.repeat is not None) and local is not None:
        if item.time is None and current.kind == "datetime":
            fill["time"] = local.strftime("%H:%M")
        if item.date is None and local.date() > now.astimezone(zone).date():
            fill["date"] = local.date().isoformat()
    moved = resolve(item.model_copy(update=fill), now, tz)
    if item.repeat is not None and moved.rule is None and item.date is None and item.time is None:
        return None  # the repeat made no sense, and it was all they asked for
    if moved.rule is not None or current.rule is None or moved.at is None:
        return moved
    # A repeating to-do keeps repeating; naming only a time changes the time for good.
    clock = current.rule.time
    if moved.kind != current.kind or (item.time is not None and item.date is None):
        clock = moved.at.astimezone(zone).strftime("%H:%M") if moved.kind == "datetime" else None
    return Due(moved.at, moved.kind, current.rule.model_copy(update={"time": clock}))


_DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def repeat_text(rule: RepeatRule) -> str:
    """ "every day", "every Monday and Thursday", "monthly on day 5"."""
    if rule.freq == "daily":
        return "every day"
    if rule.freq == "weekdays":
        return "every weekday"
    if rule.freq == "weekly":
        return "every " + " and ".join(_DAY_NAMES[d] for d in rule.days or [])
    return f"monthly on day {rule.day_of_month}"
