"""/todos, /nudges and /timezone: what they say, and the buttons under /nudges."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING, get_args

from budbyte_api import repo
from budbyte_api.commitments import store
from budbyte_api.commitments.recurrence import local_start
from budbyte_api.models import Commitment, User
from budbyte_api.nudges import changes, prefs
from budbyte_api.nudges.prefs import NudgePrefs, Tone
from budbyte_api.nudges.templates import when_text
from budbyte_api.telegram.todo_buttons import Buttons, checkin_buttons
from budbyte_api.timezones import find_timezone, zone_of

if TYPE_CHECKING:  # commands imports this module, so a runtime import would be circular
    from budbyte_api.telegram.commands import CommandContext

NUDGE_PREFIX = "nudge:"
PAUSE, RESUME, TONE = "pause", "resume", "tone"
TONES: tuple[Tone, ...] = get_args(Tone)
LIST_LIMIT = 10
READ_LIMIT = 100

NO_TODOS = "Nothing on your list 🎉 Tell me something like “remind me to call Sam at 6”."
MORE = "…and {n} more. Ask me “what do I still have to do?” or open the web app."
ZONE_HELP = "Send it with a city, like /timezone London."
ZONE_TIMES_STAY = "To-dos that already have a time keep that moment, so check them with /todos."
ZONE_UNKNOWN = "I don't know that place. Try a big city nearby, like /timezone Paris."


def _groups(rows: Sequence[Commitment], now: datetime, tz: str) -> list[tuple[str, Commitment]]:
    """Today first: a pile of old to-dos must not hide what matters now."""
    zone = zone_of(tz)
    today = now.astimezone(zone).date()

    def group(row: Commitment) -> tuple[int, str]:
        at = _when(row)
        if at is None:
            return 3, "Any time"
        day = at.astimezone(zone).date()
        if day == today:
            return 0, "Today"
        return (1, "Overdue") if day < today else (2, "Coming up")

    # Sorting is stable, so each group keeps the store's order: soonest first.
    ordered = sorted(rows, key=lambda r: group(r)[0])
    return [(group(r)[1], r) for r in ordered]


def _when(row: Commitment) -> datetime | None:
    return row.snoozed_until if row.status == "snoozed" else row.due_at


def _line(row: Commitment, now: datetime, tz: str) -> str:
    at = _when(row)
    if at is None:
        return f"• {row.title}"
    kind = "datetime" if row.status == "snoozed" else row.due_kind
    when = when_text(at, kind, now, tz)
    if row.status == "snoozed":
        when = f"snoozed until {when}"
    repeat = " · repeats" if row.recurrence else ""
    return f"• {row.title} · {when}{repeat}"


def todos_text(rows: Sequence[Commitment], now: datetime, tz: str) -> tuple[str, Buttons]:
    if not rows:
        return NO_TODOS, []
    grouped = _groups(rows, now, tz)
    shown = grouped[:LIST_LIMIT]
    lines: list[str] = []
    heading = None
    for name, row in shown:
        if name != heading:
            lines += ["", name] if lines else [name]
            heading = name
        lines.append(_line(row, now, tz))
    if len(grouped) > len(shown):
        lines += ["", MORE.format(n=len(grouped) - len(shown))]
    return "\n".join(lines), checkin_buttons([row for _, row in shown], None, now=now, tz=tz)


def _clock(value: str) -> str:
    at = time.fromisoformat(value)
    return f"{at.hour % 12 or 12}:{at.minute:02d} {'am' if at.hour < 12 else 'pm'}"


def _paused(p: NudgePrefs, now: datetime) -> bool:
    return p.paused_until is not None and p.paused_until > now


def nudges_text(p: NudgePrefs, now: datetime, tz: str, *, confirmed: bool) -> str:
    state = "on"
    if p.paused_until is not None and _paused(p, now):
        state = f"paused until {when_text(p.paused_until, 'datetime', now, tz)}"
    quiet = "none"
    if p.quiet_start != p.quiet_end:
        quiet = f"{_clock(p.quiet_start)} to {_clock(p.quiet_end)}"
    where = "Telegram" if p.channel == "telegram" else "the web chat"
    zone = tz if confirmed else f"{tz} (not set yet: send /timezone and your city)"
    return "\n".join(
        [
            f"Nudges: {state}",
            f"Tone: {p.tone}",
            f"Quiet hours: {quiet}",
            f"Morning check-in: {_clock(p.checkin_time) if p.checkin_enabled else 'off'}",
            f"At most {p.max_per_day} a day, on {where}",
            f"Time zone: {zone}",
        ]
    )


def nudges_buttons(p: NudgePrefs, now: datetime) -> Buttons:
    pause = ("Resume", RESUME) if _paused(p, now) else ("Pause today", PAUSE)
    # The button names the tone it sets, so a repeated or retried press changes nothing more.
    following = TONES[(TONES.index(p.tone) + 1) % len(TONES)]
    return [
        [(pause[0], f"{NUDGE_PREFIX}{pause[1]}")],
        [(f"Tone: make it {following}", f"{NUDGE_PREFIX}{TONE}:{following}")],
    ]


def pressed(p: NudgePrefs, data: str, now: datetime, tz: str) -> NudgePrefs | None:
    """The settings after a ``nudge:`` button. None when the button is unknown."""
    action, _, value = data.removeprefix(NUDGE_PREFIX).partition(":")
    if action == PAUSE:
        tomorrow = now.astimezone(zone_of(tz)).date() + timedelta(days=1)
        return p.model_copy(update={"paused_until": local_start(tomorrow, tz)})
    if action == RESUME:
        return p.model_copy(update={"paused_until": None})
    if action == TONE and value in TONES:
        return p.model_copy(update={"tone": value})
    return None


async def todos_message(ctx: CommandContext, user: User, now: datetime) -> tuple[str, Buttons]:
    assert ctx.session_scope is not None
    async with ctx.session_scope() as db:
        rows = await store.list_unfinished(db, user.id, limit=READ_LIMIT)
    return todos_text(rows, now, user.timezone)


async def nudges_message(ctx: CommandContext, user: User, now: datetime) -> tuple[str, Buttons]:
    assert ctx.session_scope is not None
    async with ctx.session_scope() as db:
        p = await prefs.load(db, user.id)
    text = nudges_text(p, now, user.timezone, confirmed=user.timezone_confirmed)
    return text, nudges_buttons(p, now)


async def press_nudges(
    ctx: CommandContext, tg_id: int, data: str, now: datetime
) -> tuple[str, Buttons] | None:
    """Do what a ``nudge:`` button says, for the person who pressed it. None: nothing to show."""
    assert ctx.session_scope is not None
    async with ctx.session_scope() as db:
        user = await repo.user_by_telegram(db, tg_id)
        if user is None:
            return None
        old = await prefs.load(db, user.id)
        new = pressed(old, data, now, user.timezone)
        if new is None:
            return None
        change = None
        if new != old:
            change = await changes.save_prefs(db, user.id, new, tz=user.timezone, now=now)
    if change is not None:
        await changes.apply(ctx.redis, ctx.keys, user.id, change)
    text = nudges_text(new, now, user.timezone, confirmed=user.timezone_confirmed)
    return text, nudges_buttons(new, now)


async def timezone_message(ctx: CommandContext, user: User, query: str, now: datetime) -> str:
    assert ctx.session_scope is not None
    if not query:
        clock = when_text(now, "datetime", now, user.timezone).removeprefix("today ")
        current = f"Your time zone is {user.timezone}, where it's {clock}."
        if not user.timezone_confirmed:
            current = "I don't know your time zone yet, so I'm using UTC."
        return f"{current} {ZONE_HELP}"
    zone = find_timezone(query)
    if zone is None:
        return ZONE_UNKNOWN
    async with ctx.session_scope() as db:
        change = await changes.change_timezone(db, user.id, seen=user.timezone, new=zone, now=now)
    if change is not None:
        await changes.apply(ctx.redis, ctx.keys, user.id, change)
    clock = when_text(now, "datetime", now, zone).removeprefix("today ")
    done = f"Time zone set to {zone} ✅ It's {clock} there now."
    return done if zone == user.timezone else f"{done} {ZONE_TIMES_STAY}"


__all__ = [
    "NUDGE_PREFIX",
    "nudges_message",
    "press_nudges",
    "timezone_message",
    "todos_message",
]
