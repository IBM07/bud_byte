from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from budbyte_api.models import Commitment
from budbyte_api.nudges.prefs import NudgePrefs
from budbyte_api.telegram.todo_commands import (
    LIST_LIMIT,
    nudges_buttons,
    nudges_text,
    pressed,
    todos_text,
)

NOW = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)


def _row(title: str, days: float | None = None, **kw: Any) -> Commitment:
    due = NOW + timedelta(days=days) if days is not None else None
    base: dict[str, Any] = {"status": "open", "due_kind": "datetime" if due else "none"}
    return Commitment(id=uuid4(), title=title, due_at=due, **{**base, **kw})


def test_today_comes_before_old_ones_and_undated_last() -> None:
    rows = [
        _row("Old", -3),
        _row("Now", 0.1, recurrence={"freq": "daily", "time": "14:24"}),
        _row("Later", 2, due_kind="date"),
        _row("Whenever"),
        _row("Asleep", -1, status="snoozed", snoozed_until=NOW + timedelta(hours=1)),
    ]
    text, buttons = todos_text(rows, NOW, "UTC")
    assert text == (
        "Today\n• Now · today 2:24 pm · repeats\n• Asleep · snoozed until today 1:00 pm\n\n"
        "Overdue\n• Old · Fri 25 Dec 12:00 pm\n\n"
        "Coming up\n• Later · Wed 30 Dec\n\n"
        "Any time\n• Whenever"
    )
    assert [row[0][0] for row in buttons] == [
        "✅ Now",
        "✅ Asleep",
        "✅ Old",
        "✅ Later",
        "✅ Whenever",
    ]


def test_a_long_list_is_cut_and_fits_one_message() -> None:
    text, buttons = todos_text([_row("x" * 200) for _ in range(LIST_LIMIT + 3)], NOW, "UTC")
    assert len(buttons) == LIST_LIMIT
    assert "…and 3 more" in text
    assert len(text) < 4096


def test_nudge_buttons_say_what_they_do_and_can_be_repeated() -> None:
    p = NudgePrefs()
    paused = pressed(p, "nudge:pause", NOW, "Asia/Kolkata")
    assert paused is not None
    assert paused.paused_until == datetime(2026, 12, 28, 18, 30, tzinfo=UTC)  # local midnight
    assert pressed(paused, "nudge:pause", NOW, "Asia/Kolkata") == paused
    assert pressed(paused, "nudge:resume", NOW, "UTC") == p
    assert pressed(p, "nudge:tone:rude", NOW, "UTC") is None
    assert pressed(p, "nudge:what", NOW, "UTC") is None
    assert nudges_buttons(p.model_copy(update={"tone": "playful"}), NOW)[1][0][1].endswith("gentle")


def test_settings_text() -> None:
    p = NudgePrefs(quiet_start="08:00", quiet_end="08:00", checkin_enabled=False, channel="web")
    text = nudges_text(p, NOW, "UTC", confirmed=False)
    assert "Quiet hours: none" in text
    assert "check-in: off" in text
    assert "on the web chat" in text
    assert "/timezone" in text
    ended = NudgePrefs(paused_until=NOW - timedelta(hours=1))
    assert nudges_text(ended, NOW, "UTC", confirmed=True).startswith("Nudges: on")
