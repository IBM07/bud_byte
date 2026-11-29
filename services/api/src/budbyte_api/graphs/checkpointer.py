"""Postgres checkpointer for the agent graph (LangGraph AsyncPostgresSaver on a psycopg pool)."""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

_SSLMODES = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}
POOL_MIN = 1
POOL_MAX = 4


def to_psycopg_conninfo(database_url: str) -> tuple[str, dict[str, Any]]:
    """Convert a libpq/SQLAlchemy-style URL to a psycopg conninfo plus connection kwargs.

    libpq understands ``sslmode`` / ``sslrootcert`` natively, so the query string is kept;
    only the SQLAlchemy driver suffix is dropped. kwargs are what the saver requires
    (autocommit, dict rows). A Neon ``-pooler`` host is a transaction-mode pooler, so
    server-side prepared statements are disabled (``prepare_threshold=None``).
    """
    parts = urlsplit(database_url)
    scheme = parts.scheme.split("+", 1)[0]
    if scheme not in ("postgresql", "postgres"):
        raise ValueError(f"unsupported database URL scheme: {parts.scheme!r}")
    query = dict(parse_qsl(parts.query))
    sslmode = query.get("sslmode")
    if sslmode is not None and sslmode not in _SSLMODES:
        # A typo (verify_full) must not silently become an unverified connection.
        raise ValueError(f"unsupported sslmode in database URL: {sslmode!r}")
    conninfo = urlunsplit(("postgresql", parts.netloc, parts.path, urlencode(query), ""))
    pooler = "-pooler" in (parts.hostname or "")
    kwargs: dict[str, Any] = {
        "autocommit": True,
        "row_factory": dict_row,
        "prepare_threshold": None if pooler else 0,
    }
    return conninfo, kwargs


async def open_checkpointer(
    database_url: str,
) -> tuple[AsyncPostgresSaver, AsyncConnectionPool[Any]]:
    """Open a small pool and wrap it in a saver. The caller closes the pool on shutdown."""
    conninfo, kwargs = to_psycopg_conninfo(database_url)
    pool: AsyncConnectionPool[Any] = AsyncConnectionPool(
        conninfo, min_size=POOL_MIN, max_size=POOL_MAX, kwargs=kwargs, open=False
    )
    await pool.open(wait=True)
    return AsyncPostgresSaver(pool), pool  # pyright: ignore[reportArgumentType]


async def setup_checkpointer(database_url: str) -> None:
    """Create/upgrade the checkpoint tables. Idempotent (the saver tracks its own versions)."""
    saver, pool = await open_checkpointer(database_url)
    try:
        await saver.setup()
    finally:
        await pool.close()
