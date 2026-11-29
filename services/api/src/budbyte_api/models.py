"""SQLAlchemy ORM models. Alembic migrations stay hand-written; ``Base.metadata`` lets
alembic compare them. Every per-user table carries ``user_id ... ON DELETE CASCADE``
(enforced by a test)."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
