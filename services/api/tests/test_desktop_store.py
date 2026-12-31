"""The life of one desktop action: which state may follow which."""

from __future__ import annotations

from typing import get_args

from budbyte_api.desktop.store import ALLOWED, FINAL, Status

ALL: set[str] = set(get_args(Status))


def test_every_state_is_covered() -> None:
    assert set(ALLOWED) == ALL - {"pending"}  # nothing leads back to the question


def test_nothing_leaves_a_final_state_but_a_late_report() -> None:
    assert {"done", "failed", "unknown", "denied", "expired", "cancelled"} == FINAL
    for to, before in ALLOWED.items():
        left = before & FINAL
        assert left == ({"unknown"} if to in ("done", "failed") else set()), to


def test_only_an_approved_action_is_sent() -> None:
    assert ALLOWED["sent"] == {"approved"}
    assert ALLOWED["approved"] == {"pending"}
