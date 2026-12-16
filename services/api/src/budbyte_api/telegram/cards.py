"""The "Where you left off" card as plain text (no parse_mode: user content is never escaped)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from budbyte_api.graphs.state import EpisodeCard

NO_EPISODE = (
    "Nothing to pick up yet. Once we've talked for a bit, I'll keep track of where you left off."
)
RELATIVE_DAYS = 14  # past this a date reads better than "20 days ago"


def _plural(n: int, unit: str) -> str:
    return f"{n} {unit}{'' if n == 1 else 's'} ago"


def _when(ended: datetime, now: datetime, tz: str) -> str:
    age = now - ended
    if age < timedelta(minutes=1):  # includes a clock a little behind the database's
        return "just now"
    if age < timedelta(hours=1):
        return _plural(int(age.total_seconds() // 60), "minute")
    if age < timedelta(days=1):
        return _plural(int(age.total_seconds() // 3600), "hour")
    if age < timedelta(days=RELATIVE_DAYS):
        return _plural(age.days, "day")
    try:
        local = ended.astimezone(ZoneInfo(tz))
    except ZoneInfoNotFoundError:
        local = ended.astimezone(UTC)
    return f"{local.day} {local:%b}"


def where_card(card: EpisodeCard | None, now: datetime, tz: str) -> str:
    if card is None:
        return NO_EPISODE
    ended = datetime.fromisoformat(card["ended_at"])
    if ended.tzinfo is None:
        ended = ended.replace(tzinfo=UTC)
    lines = [f"📍 Where you left off ({_when(ended, now, tz)})", card["title"]]
    if card["summary"]:
        lines += ["", card["summary"]]
    if card["open_threads"]:
        lines += ["", "Loose ends:", *(f"• {t}" for t in card["open_threads"])]
    return "\n".join(lines)
