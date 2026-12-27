"""What nudges and check-ins say. Fixed templates, no LLM: they cost nothing and cannot
promise something untrue. Pure. Titles follow a colon so any wording reads well."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from datetime import datetime, timedelta

from budbyte_api.models import Commitment
from budbyte_api.nudges.prefs import Tone
from budbyte_api.timezones import zone_of

NUDGES: dict[Tone, tuple[str, ...]] = {
    "gentle": (
        "Whenever you're ready: {title}",
        "A small reminder: {title}",
        "Just so it doesn't slip by: {title}",
    ),
    "direct": ("Now: {title}", "Due now: {title}", "It's time: {title}"),
    "playful": (
        "Psst, this one's looking at you: {title}",
        "Future you says thanks: {title}",
        "Quick win, right here: {title}",
    ),
}
MORNING: dict[Tone, str] = {
    "gentle": "Good morning ☀️ Here's today, one thing at a time.",
    "direct": "Good morning. Here's today.",
    "playful": "Rise and shine ☀️ Today's line-up:",
}
LATER: dict[Tone, str] = {
    "gentle": "Hello 👋 Here's today, one thing at a time.",
    "direct": "Here's today.",
    "playful": "Hey you 👋 Today's line-up:",
}
CHECKIN_ITEMS = 5
_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def when_text(due_at: datetime, due_kind: str, now: datetime, tz: str) -> str:
    """ "today 2:00 pm", "tomorrow", "Fri 2 Jan 9:00 am"."""
    zone = zone_of(tz)
    local, today = due_at.astimezone(zone), now.astimezone(zone).date()
    if local.date() == today:
        day = "today"
    elif local.date() == today + timedelta(days=1):
        day = "tomorrow"
    elif local.date() == today - timedelta(days=1):
        day = "yesterday"
    else:
        day = f"{_DAYS[local.weekday()]} {local.day} {_MONTHS[local.month - 1]}"
        if local.year != today.year:
            day += f" {local.year}"
    if due_kind != "datetime":
        return day
    half = "am" if local.hour < 12 else "pm"
    return f"{day} {local.hour % 12 or 12}:{local.minute:02d} {half}"


def nudge_text(tone: Tone, title: str, seed: str) -> str:
    """The same seed gives the same wording, so a retried job says the same thing."""
    options = NUDGES[tone]
    pick = int.from_bytes(hashlib.sha256(seed.encode()).digest()[:4]) % len(options)
    return options[pick].format(title=title)


def _line(row: Commitment, now: datetime, tz: str) -> str:
    if row.due_at is None:
        return row.title
    zone = zone_of(tz)
    when = when_text(row.due_at, row.due_kind, now, tz)
    if row.due_at.astimezone(zone).date() < now.astimezone(zone).date():
        return f"{row.title} (from {when})"
    if row.due_kind == "datetime":
        return f"{row.title} ({when.removeprefix('today ')})"
    return row.title


def checkin_text(
    tone: Tone,
    due: Sequence[Commitment],
    quiet: Commitment | None,
    now: datetime,
    tz: str,
    *,
    more: bool = False,
) -> str | None:
    """The morning message, or None when there is nothing to say."""
    if not due and quiet is None:
        return None
    blocks: list[str] = []
    if due:
        morning = now.astimezone(zone_of(tz)).hour < 12
        lines = [f"First: {_line(due[0], now, tz)}"]
        lines += [f"• {_line(row, now, tz)}" for row in due[1:]]
        if more:
            lines.append("…and more in your to-dos.")
        blocks += [(MORNING if morning else LATER)[tone], "\n".join(lines)]
    if quiet is not None:
        blocks.append(f"Still on your mind? {quiet.title}")
    return "\n\n".join(blocks)
