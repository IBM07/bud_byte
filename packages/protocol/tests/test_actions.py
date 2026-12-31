"""The fixed list of things a PC can be asked to do."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from budbyte_protocol.actions import (
    TIER,
    FindFile,
    Lock,
    OpenSite,
    Volume,
    action_kinds,
    parse_action,
    tier_of,
)


def test_every_action_has_a_tier() -> None:
    assert set(TIER) == action_kinds()


def test_looking_is_automatic_and_changing_asks() -> None:
    assert tier_of(FindFile(query="invoice")) == 0
    assert tier_of(Lock()) == 1
    assert tier_of(OpenSite(name="budbyte")) == 1


def test_an_action_survives_the_trip() -> None:
    action = Volume(op="set", level=40)
    assert parse_action(action.model_dump(mode="json")) == action


@pytest.mark.parametrize(
    "raw",
    [
        {"kind": "delete_file", "path": "C:/x"},
        {"kind": "lock", "command": "calc.exe"},  # nothing extra slips through
        {"kind": "find_file", "query": ""},
        {"kind": "find_file", "query": "x" * 201},
        {"kind": "volume", "op": "set"},  # to what?
        {"kind": "volume", "op": "set", "level": 101},
        {"kind": "volume", "op": "mute", "level": 5},
    ],
)
def test_anything_else_is_refused(raw: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        parse_action(raw)
