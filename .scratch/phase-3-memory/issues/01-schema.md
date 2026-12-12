Status: done
Type: feature
Acceptance: Unit + integration tests in section 3 pass; just check green

# 01 Migration 0003 (pgvector), Vector type, ORM models

Spec: [../spec.md](../spec.md). Copied from the approved plan; the spec wins on conflict.

**Ticket notes:** Do NOT run anything against Neon (dev or prod): the pgvector check on the dev branch is done later by the controller with the owner's OK. Integration tests run in CI (pgvector image).

## 3. Data model (T1)

Migration `services/api/src/budbyte_api/migrations/versions/0003_memory.py` (`revision="0003"`, `down_revision="0002"`). Copy the helper style of `0002_users_auth_llm.py` (`_pk`, `_user_id`, `_now`, `_ts`).

```sql
CREATE EXTENSION IF NOT EXISTS vector;

memories(
  id uuid pk default gen_random_uuid(),
  user_id uuid not null fk users(id) on delete cascade,
  kind text not null check (kind in ('fact','preference','person','place','routine')),
  content text not null check (char_length(content) between 1 and 500),
  content_hash text not null,               -- sha256(lower(trim(content))) hex
  source_channel text not null check (source_channel in ('telegram','web','desktop')),
  source_message_id text null,              -- chat turn id; null for manual adds
  trust text not null default 'trusted' check (trust in ('trusted','untrusted')),
  embedding vector(384) null,               -- null = pending embedding (backfilled)
  embed_model text null,
  tsv tsvector generated always as (to_tsvector('english', content)) stored,
  salience real not null default 0.5 check (salience between 0 and 1),
  pinned boolean not null default false,
  recall_count integer not null default 0,
  last_recalled_at timestamptz null,
  superseded_by uuid null references memories(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
)
unique index uq_memories_user_hash on memories(user_id, content_hash) where superseded_by is null
index ix_memories_user_active on memories(user_id, created_at desc) where superseded_by is null
gin index ix_memories_tsv on memories using gin(tsv)

profiles(user_id uuid pk fk users cascade, markdown text not null default '' check (char_length(markdown) <= 4000),
         version integer not null default 0, updated_at timestamptz not null default now())

profile_revisions(
  id uuid pk, user_id uuid fk cascade,
  author text not null check (author in ('you','budbyte')),
  status text not null check (status in ('proposed','applied','dismissed')),
  reason text not null default '',
  before text not null, after text not null,
  created_at timestamptz default now(), decided_at timestamptz null)
index ix_profile_revisions_user on profile_revisions(user_id, created_at desc)
unique index uq_profile_one_proposal on profile_revisions(user_id) where status = 'proposed'

episodes(
  id uuid pk, user_id uuid fk cascade,
  status text not null check (status in ('open','closed')),
  started_at timestamptz not null, ended_at timestamptz not null,
  turn_count integer not null default 0,     -- user turns only
  channels text[] not null default '{}',
  last_message_id text not null,
  title text null, summary text null, open_threads jsonb not null default '[]',
  summarized_for text null,                  -- last_message_id the summary covers
  created_at timestamptz default now())
unique index uq_episodes_one_open on episodes(user_id) where status = 'open'
index ix_episodes_user_ended on episodes(user_id, ended_at desc)
```

`downgrade()` drops the four tables. It does **not** drop the extension (other DBs may use it, and dropping is harmless to skip).

**Vector column type (no numpy, no `pgvector` package):** create `services/api/src/budbyte_api/db_types.py`.

```python
class Vector(UserDefinedType[list[float]]):
    cache_ok = True

    def __init__(self, dims: int) -> None:
        self.dims = dims

    def get_col_spec(self, **_: Any) -> str:
        return f"vector({self.dims})"

    def bind_processor(self, dialect):
        return lambda v: None if v is None else to_literal(v)

    def result_processor(self, dialect, coltype):
        return lambda v: None if v is None else from_literal(v)

    def bind_expression(self, bindvalue):
        return sa.cast(bindvalue, self)  # '[..]'::vector


def to_literal(v: Sequence[float]) -> str:
    return "[" + ",".join(f"{x:.6g}" for x in v) + "]"


def from_literal(s: str) -> list[float]:
    return [float(x) for x in s.strip("[]").split(",")] if s != "[]" else []
```
Add unit tests for the round trip and for `to_literal` rejecting NaN/inf (raise `ValueError`).

**ORM models** go in `models.py` (`Memory`, `Profile`, `ProfileRevision`, `Episode`), mirroring the SQL. `tsv` is mapped as `Computed(...)` or left out of the ORM (prefer leaving it out: it's only read in raw SQL). The existing test that every per-user table carries `user_id ... ON DELETE CASCADE` covers the new tables automatically. Run it.

**Tests (T1):**
- `test_models.py`: the new tables have `user_id` with cascade (existing test), and the check constraints exist.
- Integration: `test_migration_0003_upgrade_downgrade_upgrade` (copy `test_migration_0002_...`), insert a memory with a vector and read it back, the generated `tsv` is populated, and the one-open-episode / one-proposal unique indexes reject a second row.

**T0 checks on the Neon dev branch** (with the owner's OK; host printed first): `CREATE EXTENSION IF NOT EXISTS vector;` succeeds and `SELECT extversion FROM pg_extension WHERE extname='vector'` is ≥ 0.7. Note it in `docs/services/neon.md`.


## Comments
