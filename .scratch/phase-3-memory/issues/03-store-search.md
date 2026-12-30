Status: done (live 2026-12-16; checked against the code 2026-12-30)
Type: feature
Blocked by: 01, 02
Acceptance: Unit + integration tests listed pass; just check green

# 03 Strength, store, hybrid search, MemoryService core

Spec: [../spec.md](../spec.md). Copied from the approved plan; the spec wins on conflict.

**Ticket notes:** Integration tests for search: keyword-only hits, vector-only hits with FakeEmbedder, superseded rows excluded, user isolation (user B never sees A's rows), pinned memories outrank stale ones at equal RRF, touch updates counters. In MemoryService implement only recall/add_manual/edit/forget/list plus constructor; leave `episodes` and `profiles` attributes as None-typed placeholders (Optional) that later tickets fill, or omit them; save_from_message comes in ticket 04. Wire MemoryService into chat/factory.py and ChatService(memory=...) attribute and app.state.memory now (no behaviour change yet).

### 4.1 Strength (decay): `memory/strength.py`
```
age_days  = (now - coalesce(last_recalled_at, created_at)) / 86400
half_life = 14 * (1 + recall_count) * (0.5 + salience)        # days
strength  = 1.0 if pinned else max(0.05, exp(-ln2 * age_days / half_life))
```
- Python `strength(salience, recall_count, created_at, last_recalled_at, pinned, now) -> float`.
- SQL twin `STRENGTH_SQL` (a string constant), used inside search and list queries. Use `extract(epoch from (:now - coalesce(last_recalled_at, created_at)))/86400.0`.
- **Test:** the Python and SQL versions agree within 1e-6 on 20 generated cases (integration test). Unit tests: pinned → 1; a fresh memory → 1; at exactly one half-life → 0.5; the floor is 0.05; more recalls → slower decay.


### 4.2 Hybrid search: `memory/search.py`
Constants in `memory/config.py`: `VECTOR_CANDIDATES=50, TEXT_CANDIDATES=50, RRF_K=60, MIN_COS=0.55, TURN_K=5, RECALL_K=8, FORGET_K=3, FORGET_MIN_COS=0.6, DEDUPE_COS=0.90`.

One SQL statement (`text()` with bound params; `:qvec` passed as the `to_literal` string):
```sql
WITH v AS (
  SELECT id, 1 - (embedding <=> CAST(:qvec AS vector)) AS cos,
         row_number() OVER (ORDER BY embedding <=> CAST(:qvec AS vector)) AS r
  FROM memories
  WHERE user_id = :uid AND superseded_by IS NULL AND embedding IS NOT NULL
  ORDER BY embedding <=> CAST(:qvec AS vector) LIMIT :vn),
q AS (SELECT replace(plainto_tsquery('english', :q)::text, '&', '|') AS s),
t AS (
  SELECT m.id, row_number() OVER (ORDER BY ts_rank_cd(m.tsv, to_tsquery('english', q.s)) DESC) AS r
  FROM memories m, q
  WHERE q.s <> '' AND m.user_id = :uid AND m.superseded_by IS NULL
    AND m.tsv @@ to_tsquery('english', q.s)
  ORDER BY ts_rank_cd(m.tsv, to_tsquery('english', q.s)) DESC LIMIT :tn),
f AS (
  SELECT id, sum(1.0 / (:rrfk + r)) AS rrf, max(cos) AS cos, bool_or(lex) AS lex
  FROM (SELECT id, r, cos, false AS lex FROM v UNION ALL SELECT id, r, NULL, true FROM t) u
  GROUP BY id)
SELECT m.id, m.kind, m.content, m.trust, m.source_channel, m.pinned, m.created_at,
       m.last_recalled_at, f.cos, f.lex, (<STRENGTH_SQL>) AS strength,
       f.rrf * (0.5 + 0.5 * (<STRENGTH_SQL>)) AS score
FROM f JOIN memories m ON m.id = f.id AND m.user_id = :uid
WHERE f.lex OR f.cos >= :min_cos
ORDER BY score DESC LIMIT :k
```
- The `|` rewrite makes full-text an OR over lexemes, so a long chat message still gets keyword hits. Plain `websearch_to_tsquery` would AND every word together.
- If the query embedding is unavailable (`EmbeddingUnavailable`), run only the `t` branch (pass `qvec=None` and build the SQL without `v`). Write two SQL constants rather than string-concatenating at runtime.
- `search(...)` returns `list[Recalled]` (a frozen dataclass: `id, kind, content, trust, source_channel, pinned, created_at, last_recalled_at, strength, score, cos`).
- When `touch=True`, one `UPDATE memories SET recall_count = recall_count + 1, last_recalled_at = :now WHERE user_id=:uid AND id = ANY(:ids)`.


### 4.3 Writing memories: `memory/store.py`
`async def store(db, *, user_id, items: list[NewMemory], vectors: list[list[float] | None], now) -> list[StoreOutcome]`

`NewMemory` holds `kind, content, salience, trust, source_channel, source_message_id, supersedes: UUID | None`. For each item:
1. `content = " ".join(content.split())[:500]`, `content_hash = sha256(content.lower())`.
2. If `supersedes` is set AND that id belongs to `user_id` and is active: insert the new row, then `UPDATE memories SET superseded_by=:new WHERE id=:old AND user_id=:uid`. Outcome `superseded`.
3. Else if a vector exists: find the nearest active memory (`ORDER BY embedding <=> :v LIMIT 1`). If cos ≥ `DEDUPE_COS`: reinforce it (`salience = least(1, greatest(salience, :s) + 0.1)`, `updated_at=now`, `last_recalled_at=now`). Outcome `reinforced`.
4. Else `INSERT ... ON CONFLICT (user_id, content_hash) WHERE superseded_by IS NULL DO UPDATE SET updated_at = now()`. Outcome `inserted` or `reinforced`.
5. An untrusted item never supersedes a trusted memory (ignore `supersedes` in that case).

The other functions in `store.py`:
- `list_memories(db, user_id, *, limit, cursor, kind)`: keyset pagination on `(created_at desc, id desc)`. The cursor is `base64(json([iso, id]))`.
- `get`, `update(user_id, id, content?, kind?, pinned?)`: a content change resets `embedding=NULL` and the caller re-embeds.
- `delete(user_id, ids) -> int`.
- `missing_embeddings(user_id, limit) -> list[(id, content)]` and `set_embedding(user_id, id, vector, model)`.


### 4.7 MemoryService facade: `memory/service.py`
One object the graph, worker, routes and Telegram use:
```python
class MemoryService:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], gateway: Gateway,
                 embedder_ready: bool, redis: Redis, keys: RedisKeys, clock: Callable[[], datetime]) -> None
    async def recall(self, user_id, query, *, k, min_cos=MIN_COS, touch=True, lane=Lane.INTERACTIVE) -> list[Recalled]
    async def save_from_message(self, user_id, text, *, channel, message_id, trust, lane) -> list[StoreOutcome]
    async def add_manual(self, user_id, content, kind) -> Recalled-like row
    async def edit(...), forget(user_id, ids) -> int, list(...), profile(user_id) -> ProfileView
    episodes: EpisodeTracker; profiles: ProfileService
```
- Each method opens its own session via `sessions()` with `begin()` (commit on success), like `worker._session_scope`.
- `recall` catches `EmbeddingUnavailable`/`QuotaExhausted` around the query embedding and falls back to keyword-only search. It **never raises to the chat path** on embedding problems. DB errors propagate, and the graph node catches them (4.9).
- Built in `chat/factory.py::build_chat_service` when a database URL exists. `ChatService` gains `memory: MemoryService | None`. The api's `app.state.memory` is set from the same object (find where `app.state.gateway` is set in `main.py` and mirror it).


## Comments
