"""Custom column types. ``Vector`` maps pgvector's ``vector(n)`` without numpy or the
``pgvector`` package: values cross the wire as text literals like ``[0.1,0.2]``."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Dialect
from sqlalchemy.types import UserDefinedType


def to_literal(v: Sequence[float]) -> str:
    # NaN/inf are valid floats but pgvector rejects them; fail early with a clear error.
    if not all(math.isfinite(x) for x in v):
        raise ValueError("vector values must be finite")
    return "[" + ",".join(f"{x:.6g}" for x in v) + "]"


def from_literal(s: str) -> list[float]:
    s = s.strip("[]")
    return [float(x) for x in s.split(",")] if s else []


class Vector(UserDefinedType[list[float]]):
    cache_ok = True

    def __init__(self, dims: int) -> None:
        self.dims = dims

    def get_col_spec(self, **_: Any) -> str:
        return f"vector({self.dims})"

    # SQLAlchemy's processor aliases are private; plain callables are accepted at runtime.
    def bind_processor(self, dialect: Dialect) -> Callable[[Any], Any]:  # pyright: ignore[reportIncompatibleMethodOverride]
        def process(value: list[float] | None) -> str | None:
            return None if value is None else to_literal(value)

        return process

    def result_processor(self, dialect: Dialect, coltype: object) -> Callable[[Any], Any]:  # pyright: ignore[reportIncompatibleMethodOverride]
        def process(value: Any) -> list[float] | None:
            return None if value is None else from_literal(str(value))

        return process

    def bind_expression(self, bindvalue: Any) -> Any:
        return sa.cast(bindvalue, self)
