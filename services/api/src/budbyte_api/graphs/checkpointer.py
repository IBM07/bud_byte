"""Postgres checkpointer for the agent graph (LangGraph AsyncPostgresSaver on a psycopg pool)."""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

_SSLMODES = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}
# Neon closes idle connections (and suspends an idle compute after 5 min), so a pooled
# connection can be dead by the time a request borrows it. `check` pings it on checkout and
# reconnects if needed; min_size=0 + max_idle<300 s close idle ones before Neon does.
POOL_OPTIONS: dict[str, Any] = {
    "min_size": 0,
    "max_size": 4,
    "max_idle": 240.0,
    "check": AsyncConnectionPool.check_connection,
}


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


def checkpoint_serde() -> JsonPlusSerializer:
    """Serializer that allows our own state types. LangGraph warns on (and will later refuse)
    unregistered types loaded from a checkpoint; the graph state stores a ``Route``."""
    return JsonPlusSerializer(allowed_msgpack_modules=[("budbyte_api.graphs.state", "Route")])


async def open_checkpointer(
    database_url: str,
) -> tuple[AsyncPostgresSaver, AsyncConnectionPool[Any]]:
    """Open a small pool and wrap it in a saver. The caller closes the pool on shutdown."""
    conninfo, kwargs = to_psycopg_conninfo(database_url)
    pool: AsyncConnectionPool[Any] = AsyncConnectionPool(
        conninfo, kwargs=kwargs, open=False, **POOL_OPTIONS
    )
    await pool.open(wait=True)
    return AsyncPostgresSaver(pool, serde=checkpoint_serde()), pool  # pyright: ignore[reportArgumentType]


async def setup_checkpointer(database_url: str) -> None:
    """Create/upgrade the checkpoint tables. Idempotent (the saver tracks its own versions)."""
    saver, pool = await open_checkpointer(database_url)
    try:
        await saver.setup()
    finally:
        await pool.close()
