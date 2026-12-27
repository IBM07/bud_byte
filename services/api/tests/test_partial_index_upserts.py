"""Upserts on partial indexes must spell the index condition as literal SQL."""

from __future__ import annotations

import re
from pathlib import Path

import budbyte_api


def test_index_conditions_are_literal_sql() -> None:
    root = Path(budbyte_api.__file__).parent
    found = [
        m
        for path in root.rglob("*.py")
        for m in re.findall(r"index_where=(.*)", path.read_text("utf-8"))
    ]
    assert len(found) >= 3
    assert [m for m in found if not m.startswith("text(")] == []
