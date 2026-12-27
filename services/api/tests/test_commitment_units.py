from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from budbyte_api.commitments.store import clean_title, dedupe_key, nudge_time
from budbyte_api.commitments.types import InvalidCommitment
from budbyte_api.models import Commitment

DUE = datetime(2026, 12, 28, 14, 0, tzinfo=UTC)


def test_titles_are_tidied_and_capped() -> None:
    assert clean_title("  call \n Sam ") == "call Sam"
    assert len(clean_title("x" * 500)) == 200
    with pytest.raises(InvalidCommitment):
        clean_title(" \n ")


def test_dedupe_ignores_case_and_spacing_but_not_the_due_time() -> None:
    assert dedupe_key("Call  Sam", DUE) == dedupe_key("call sam", DUE)
    assert dedupe_key("call sam", DUE) != dedupe_key("call sam", DUE + timedelta(hours=1))
    assert dedupe_key("call sam", DUE) != dedupe_key("call sam", None)


@pytest.mark.parametrize(
    ("status", "kind", "expected"),
    [
        ("open", "datetime", DUE),
        ("open", "date", None),  # the check-in covers date-only to-dos
        ("done", "datetime", None),
        ("snoozed", "date", DUE + timedelta(hours=1)),
    ],
)
def test_nudge_time(status: str, kind: str, expected: datetime | None) -> None:
    row = Commitment(
        status=status, due_kind=kind, due_at=DUE, snoozed_until=DUE + timedelta(hours=1)
    )
    assert nudge_time(row) == expected
