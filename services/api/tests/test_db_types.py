from __future__ import annotations

import math

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from budbyte_api.db_types import Vector, from_literal, to_literal


def test_round_trip() -> None:
    v = [0.0, 1.5, -2.25, 0.125]
    assert from_literal(to_literal(v)) == v


def test_literal_format() -> None:
    assert to_literal([1.0, 2.5]) == "[1,2.5]"


def test_empty_vector() -> None:
    assert to_literal([]) == "[]"
    assert from_literal("[]") == []


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_to_literal_rejects_non_finite(bad: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        to_literal([0.1, bad])


def test_col_spec() -> None:
    assert Vector(384).get_col_spec() == "vector(384)"


def test_bind_and_result_processors() -> None:
    d = postgresql.dialect()
    t = Vector(3)
    bind = t.bind_processor(d)
    res = t.result_processor(d, None)
    assert bind is not None
    assert res is not None
    assert bind(None) is None
    assert bind([1.0, 2.0, 3.0]) == "[1,2,3]"
    assert res(None) is None
    assert res("[1,2,3]") == [1.0, 2.0, 3.0]


def test_bind_expression_casts_to_vector() -> None:
    tbl = sa.table("t", sa.column("e", Vector(3)))
    sql = str(sa.insert(tbl).values(e=[1.0, 2.0, 3.0]).compile(dialect=postgresql.dialect()))
    assert "CAST(" in sql
    assert "vector(3)" in sql
