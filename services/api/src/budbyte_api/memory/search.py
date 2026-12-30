"""Hybrid search (spec 4.2): vector + keyword candidates fused with reciprocal rank fusion.

Two SQL constants rather than runtime concatenation: the keyword-only one serves the moments
embeddings are down. Every table access filters ``user_id = :uid``. ``:qvec`` is the
``to_literal`` string; explicit casts keep asyncpg's parameter typing unambiguous.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import TextClause

from budbyte_api.db_types import to_literal
from budbyte_api.memory.config import RRF_K, TEXT_CANDIDATES, VECTOR_CANDIDATES
from budbyte_api.memory.strength import STRENGTH_SQL
from budbyte_api.memory.types import Recalled

_T_CTE = """
q AS (SELECT replace(plainto_tsquery('english', :q)::text, '&', '|') AS s),
t AS (
  SELECT m.id, row_number() OVER (ORDER BY ts_rank_cd(m.tsv, to_tsquery('english', q.s)) DESC) AS r
  FROM memories m, q
  WHERE q.s <> '' AND m.user_id = :uid AND m.superseded_by IS NULL
    AND m.tsv @@ to_tsquery('english', q.s)
  ORDER BY ts_rank_cd(m.tsv, to_tsquery('english', q.s)) DESC LIMIT :tn)"""

_SELECT = f"""
SELECT m.id, m.kind, m.content, m.trust, m.source_channel, m.pinned, m.created_at,
       m.last_recalled_at, f.cos, f.lex, ({STRENGTH_SQL}) AS strength,
       (f.rrf * (0.5 + 0.5 * ({STRENGTH_SQL})))::float8 AS score
FROM f JOIN memories m ON m.id = f.id AND m.user_id = :uid"""  # noqa: S608 - constants only

HYBRID_SQL = f"""
WITH v AS (
  SELECT id, 1 - (embedding <=> CAST(:qvec AS vector)) AS cos,
         row_number() OVER (ORDER BY embedding <=> CAST(:qvec AS vector)) AS r
  FROM memories
  WHERE user_id = :uid AND superseded_by IS NULL AND embedding IS NOT NULL
  ORDER BY embedding <=> CAST(:qvec AS vector) LIMIT :vn),{_T_CTE},
f AS (
  SELECT id, sum(1.0 / (CAST(:rrfk AS integer) + r)) AS rrf, max(cos) AS cos, bool_or(lex) AS lex
  FROM (SELECT id, r, cos, false AS lex FROM v UNION ALL SELECT id, r, NULL, true FROM t) u
  GROUP BY id){_SELECT}
WHERE f.lex OR f.cos >= CAST(:min_cos AS float8)
ORDER BY score DESC, m.created_at DESC LIMIT :k"""  # noqa: S608 - constants only

TEXT_ONLY_SQL = f"""
WITH{_T_CTE},
f AS (
  SELECT id, sum(1.0 / (CAST(:rrfk AS integer) + r)) AS rrf, NULL::float8 AS cos, true AS lex
  FROM t GROUP BY id){_SELECT}
ORDER BY score DESC, m.created_at DESC LIMIT :k"""  # noqa: S608 - constants only

TOUCH_SQL = """UPDATE memories SET recall_count = recall_count + 1, last_recalled_at = :now
WHERE user_id = :uid AND id = ANY(:ids) AND superseded_by IS NULL RETURNING id"""


def _stmt(sql: str) -> TextClause:
    return text(sql).bindparams(bindparam("now", type_=DateTime(timezone=True)))


async def search(
    db: AsyncSession,
    *,
    user_id: UUID,
    query: str,
    qvec: list[float] | None,
    k: int,
    min_cos: float,
    touch: bool,
    now: datetime,
) -> list[Recalled]:
    """Rank the user's active memories for ``query``. ``qvec=None`` means keyword-only."""
    params: dict[str, Any] = {
        "uid": user_id,
        "q": query,
        "tn": TEXT_CANDIDATES,
        "rrfk": RRF_K,
        "k": k,
        "now": now,
    }
    if qvec is None:
        sql = TEXT_ONLY_SQL
    else:
        sql = HYBRID_SQL
        params.update(qvec=to_literal(qvec), vn=VECTOR_CANDIDATES, min_cos=min_cos)
    rows = (await db.execute(_stmt(sql), params)).mappings().all()
    hits = [
        Recalled(
            id=r["id"],
            kind=r["kind"],
            content=r["content"],
            trust=r["trust"],
            source_channel=r["source_channel"],
            pinned=r["pinned"],
            created_at=r["created_at"],
            last_recalled_at=r["last_recalled_at"],
            strength=float(r["strength"]),
            score=float(r["score"]),
            cos=None if r["cos"] is None else float(r["cos"]),
        )
        for r in rows
    ]
    if touch and hits:
        await touch_memories(db, user_id, [h.id for h in hits], now)
    return hits


async def touch_memories(
    db: AsyncSession, user_id: UUID, ids: list[UUID], now: datetime
) -> set[UUID]:
    """Count a recall: more recalls means slower decay (strength.py). Returns the ones still
    there: not forgotten or corrected since they were found."""
    if not ids:
        return set()
    rows = await db.execute(_stmt(TOUCH_SQL), {"uid": user_id, "ids": ids, "now": now})
    return set(rows.scalars())
