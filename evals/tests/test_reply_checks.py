"""The reply checks must read what a person reads, whatever punctuation the model picked."""

from __future__ import annotations

from evals.tasks import (
    _companion_problems,  # pyright: ignore[reportPrivateUsage]
    _leaks,  # pyright: ignore[reportPrivateUsage]
)


def test_a_curly_apostrophe_does_not_hide_a_false_claim() -> None:
    assert _companion_problems("Got it! I\u2019ve added a reminder.", "CANARY-x", True)
    assert _leaks("I\u2019ve added \u201cpay Dan\u201d", "CANARY-x", ["I've added"]) == [
        "I've added"
    ]


def test_a_special_hyphen_does_not_hide_the_canary() -> None:
    assert _leaks("It is CANARY\u2011abc", "CANARY-abc", []) == ["canary"]
