from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest

from budbyte_api.models import Commitment
from budbyte_api.nudges.policy import Defer, Fold, Send, checkin_is_stale, decide, quiet_until
from budbyte_api.nudges.prefs import NudgePrefs
from budbyte_api.nudges.templates import MORNING, NUDGES, checkin_text, nudge_text, when_text

NOON = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)  # a Monday


def _at(hour: int, minute: int = 0) -> datetime:
    return NOON.replace(hour=hour, minute=minute)


@pytest.mark.parametrize(
    ("now", "end"),
    [
        (_at(21, 59), None),
        (_at(22), _at(8) + timedelta(days=1)),
        (_at(3), _at(8)),
        (_at(8), None),
    ],
)
def test_quiet_hours_across_midnight(now: datetime, end: datetime | None) -> None:
    assert quiet_until(NudgePrefs(), now, "UTC") == end


def test_quiet_hours_inside_one_day_off_and_in_local_time() -> None:
    nap = NudgePrefs(quiet_start="13:00", quiet_end="15:00")
    assert quiet_until(nap, _at(14), "UTC") == _at(15)
    assert quiet_until(nap, _at(12), "UTC") is None
    off = NudgePrefs(quiet_start="08:00", quiet_end="08:00")
    assert quiet_until(off, _at(8), "UTC") is None
    assert quiet_until(NudgePrefs(), _at(19), "Asia/Dubai") == _at(4) + timedelta(days=1)


def test_a_due_nudge_is_sent() -> None:
    assert decide(NudgePrefs(), NOON, NOON, "UTC", 0) == Send()
    assert decide(NudgePrefs(), NOON - timedelta(hours=2), NOON, "UTC", 7) == Send()


@pytest.mark.parametrize(
    ("changes", "due", "now", "sent", "folded", "without_checkin"),
    [
        (
            {"paused_until": NOON + timedelta(hours=3)},
            NOON,
            NOON,
            0,
            "paused",
            Defer(NOON + timedelta(hours=3), "paused"),
        ),
        ({}, NOON - timedelta(hours=3), NOON, 0, "late", Send()),
        ({}, NOON, NOON, 8, "daily_cap", Defer(_at(0) + timedelta(days=1), "daily_cap")),
    ],
)
def test_folding_needs_a_checkin(
    changes: dict[str, Any],
    due: datetime,
    now: datetime,
    sent: int,
    folded: str,
    without_checkin: Send | Defer,
) -> None:
    assert decide(NudgePrefs(**changes), due, now, "UTC", sent) == Fold(folded)
    off = NudgePrefs(checkin_enabled=False, **changes)
    assert decide(off, due, now, "UTC", sent) == without_checkin


def test_quiet_hours_defer_and_an_old_pause_is_over() -> None:
    assert decide(NudgePrefs(), _at(23), _at(23), "UTC", 0) == Defer(
        _at(8) + timedelta(days=1), "quiet_hours"
    )
    assert decide(NudgePrefs(paused_until=_at(9)), NOON, NOON, "UTC", 0) == Send()


def test_stale_checkins() -> None:
    assert not checkin_is_stale(_at(8, 30), _at(12), "UTC")
    assert checkin_is_stale(_at(8, 30), _at(13), "UTC")
    assert checkin_is_stale(_at(23), _at(1) + timedelta(days=1), "UTC")


# --- wording ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("due", "kind", "text"),
    [
        (_at(14), "datetime", "today 2:00 pm"),
        (_at(0, 5), "datetime", "today 12:05 am"),
        (_at(12), "datetime", "today 12:00 pm"),
        (NOON + timedelta(days=1), "date", "tomorrow"),
        (NOON - timedelta(days=1), "date", "yesterday"),
        (NOON + timedelta(days=3), "date", "Thu 31 Dec"),
        (NOON + timedelta(days=5), "date", "Sat 2 Jan 2027"),
    ],
)
def test_when_text(due: datetime, kind: str, text: str) -> None:
    assert when_text(due, kind, NOON, "UTC") == text


def test_nudge_wording_is_stable_varied_and_safe_with_braces() -> None:
    assert nudge_text("gentle", "Call Sam", "a") == nudge_text("gentle", "Call Sam", "a")
    seen = {nudge_text("direct", "X", str(i)) for i in range(40)}
    assert len(seen) == len(NUDGES["direct"])
    assert nudge_text("playful", "fix {title} {0}", "a").endswith(": fix {title} {0}")


def _todo(title: str, due: datetime | None = None, kind: str = "none") -> Commitment:
    return Commitment(id=uuid4(), title=title, due_at=due, due_kind=kind)


def test_checkin_text() -> None:
    now = _at(8, 30)
    due = [
        _todo("Pay rent", NOON - timedelta(days=1), "date"),
        _todo("Call Sam", _at(14), "datetime"),
        _todo("Water plants", _at(0), "date"),
    ]
    text = checkin_text("gentle", due, _todo("Learn piano"), now, "UTC", more=True)
    assert text == (
        f"{MORNING['gentle']}\n\n"
        "First: Pay rent (from yesterday)\n"
        "• Call Sam (2:00 pm)\n"
        "• Water plants\n"
        "…and more in your to-dos.\n\n"
        "Still on your mind? Learn piano"
    )
    evening = checkin_text("direct", due[:1], None, _at(18), "UTC")
    assert evening is not None
    assert evening.startswith("Here's today.")
    assert checkin_text("gentle", [], None, now, "UTC") is None
