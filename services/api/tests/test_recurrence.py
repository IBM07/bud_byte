"""next_occurrence: pure repeat maths, including daylight saving and month ends."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from budbyte_api.commitments.recurrence import next_occurrence
from budbyte_api.commitments.types import RepeatRule


def _utc(*parts: int) -> datetime:
    return datetime(*parts, tzinfo=UTC)  # type: ignore[arg-type, misc]


def _next(after: datetime, tz: str = "UTC", **rule: object) -> datetime:
    return next_occurrence(RepeatRule.model_validate(rule), after, tz)


def test_daily_is_strictly_after() -> None:
    at = _utc(2026, 12, 28, 9, 0)
    assert _next(at, freq="daily", time="09:00") == _utc(2026, 12, 29, 9, 0)
    assert _next(_utc(2026, 12, 28, 8, 59), freq="daily", time="09:00") == at


def test_a_date_only_rule_lands_on_local_midnight() -> None:
    # 20:30 UTC on the 28th is already 00:30 on the 29th in Dubai (UTC+4).
    got = _next(_utc(2026, 12, 28, 20, 30), "Asia/Dubai", freq="daily")
    assert got == _utc(2026, 12, 29, 20, 0)


def test_weekdays_skip_the_weekend() -> None:
    friday = _utc(2027, 1, 1, 9, 0)
    assert _next(friday, freq="weekdays", time="09:00") == _utc(2027, 1, 4, 9, 0)


def test_weekly_on_chosen_days() -> None:
    monday = _utc(2026, 12, 28, 9, 0)
    rule: dict[str, Any] = {"freq": "weekly", "days": [0, 3], "time": "09:00"}
    thursday = _next(monday, **rule)
    assert thursday == _utc(2026, 12, 31, 9, 0)
    assert _next(thursday, **rule) == _utc(2027, 1, 4, 9, 0)


def test_monthly_uses_the_last_day_of_a_short_month() -> None:
    rule: dict[str, Any] = {"freq": "monthly", "day_of_month": 31, "time": "10:00"}
    feb = _next(_utc(2027, 1, 31, 10, 0), **rule)
    assert feb == _utc(2027, 2, 28, 10, 0)
    assert _next(feb, **rule) == _utc(2027, 3, 31, 10, 0)  # does not drift to the 28th
    assert _next(_utc(2028, 1, 31, 10, 0), **rule) == _utc(2028, 2, 29, 10, 0)


def test_monthly_crosses_the_year() -> None:
    assert _next(_utc(2026, 12, 5), freq="monthly", day_of_month=1) == _utc(2027, 1, 1)


def test_wall_clock_time_survives_daylight_saving() -> None:
    # London moves from UTC+0 to UTC+1 on 2027-03-28, and back on 2027-10-31.
    rule: dict[str, Any] = {"freq": "daily", "time": "09:00"}
    assert _next(_utc(2027, 3, 27, 9, 0), "Europe/London", **rule) == _utc(2027, 3, 28, 8, 0)
    assert _next(_utc(2027, 10, 30, 8, 0), "Europe/London", **rule) == _utc(2027, 10, 31, 9, 0)


def test_a_time_inside_the_spring_gap_still_moves_forward() -> None:
    rule: dict[str, Any] = {"freq": "daily", "time": "01:30"}  # skipped on 2027-03-28
    got = _next(_utc(2027, 3, 27, 1, 30), "Europe/London", **rule)
    assert got == _utc(2027, 3, 28, 1, 30)
    assert _next(got, "Europe/London", **rule) == _utc(2027, 3, 29, 0, 30)


def test_the_repeated_autumn_hour_fires_once() -> None:
    rule: dict[str, Any] = {"freq": "daily", "time": "01:30"}
    first = _next(_utc(2027, 10, 30, 12, 0), "Europe/London", **rule)
    assert first == _utc(2027, 10, 31, 0, 30)
    assert _next(first, "Europe/London", **rule) == _utc(2027, 11, 1, 1, 30)


@pytest.mark.parametrize(
    "bad",
    [
        {"freq": "weekly"},
        {"freq": "weekly", "days": []},
        {"freq": "weekly", "days": [7]},
        {"freq": "monthly"},
        {"freq": "monthly", "day_of_month": 32},
        {"freq": "daily", "days": [1]},
        {"freq": "daily", "time": "25:00"},
        {"freq": "yearly"},
    ],
)
def test_invalid_rules_are_rejected(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        RepeatRule.model_validate(bad)


def test_days_are_sorted_and_unique() -> None:
    assert RepeatRule(freq="weekly", days=[3, 0, 3]).days == [0, 3]
