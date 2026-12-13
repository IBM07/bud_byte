# Memory (Phase 3)

Source of truth for how BudByte remembers. Code: `services/api/src/budbyte_api/memory/`. Terms: [../../GLOSSARY.md](../../GLOSSARY.md). Embedding decision: [ADR 0007](../adr/0007-embeddings-cloudflare.md). Service setup: [../services/cloudflare.md](../services/cloudflare.md).

## Data model
Migration `0003_memory` adds four tables. Every query on them filters `user_id`.
- **memories**: one durable fact. Fields: `kind` (fact, preference, person, place, routine), `content`, `salience` (0 to 1), `pinned`, `trust` (`trusted` or `untrusted`), `source_channel` (telegram, web, desktop), `recall_count`, `last_recalled_at`, `superseded_by`, `embedding` (vector(384), nullable), `embed_model`, `content_hash`, generated `tsv` for full-text search. Unique on `(user_id, content_hash)` among active rows. Stored text has `<>{}` defanged.
- **episodes**: one stretch of conversation (title, summary, open threads, status open or closed, started and ended times, turn count).
- **profiles** and **profile_revisions**: the user's markdown note, with a version for conflict checks, and the history of proposals and edits.

## Strength (decay on read)
Nothing is stored and there is no cron. Strength is a pure function in `strength.py`, with an SQL twin (`STRENGTH_SQL`) used for ranking; a test pins the two together.

```
half_life_days = 14 * (1 + recall_count) * (0.5 + salience)
age_days       = max(0, now - (last_recalled_at or created_at))
strength       = max(0.05, exp(max(-50, -ln2 * age_days / half_life_days)))   # pinned = 1.0
```
Every recall resets the clock and lengthens the half-life. The exponent is clamped at -50 so Postgres `exp()` cannot underflow.

| salience | recalled | half-life | strength 30 days after last touch |
|---|---|---|---|
| 0.5 | never | 14 days | 0.23 |
| 0.9 | never | 19.6 days | 0.35 |
| 0.5 | once | 28 days | 0.48 |
| any | pinned | n/a | 1.00 |

Strength never deletes anything; it only ranks. Floor 0.05.

## Search
`search.py`, one SQL statement per call, fused with reciprocal rank fusion (RRF, k = 60):
1. **Vector candidates**: exact cosine scan of the user's active memories (`<=>`), top 50. No HNSW index: a global index filters by user after the nearest-neighbour step and can silently return too few rows. A btree on `user_id` plus an exact scan is fast below about 10k memories per user. Revisit with `hnsw.iterative_scan` past that.
2. **Keyword candidates**: Postgres full text over `tsv`, top 50. The query is OR-ed (`plainto_tsquery` with `&` replaced by `|`) so one matching word is enough.
3. **Fuse**: `rrf = sum(1 / (60 + rank))`, final `score = rrf * (0.5 + 0.5 * strength)`. A vector-only hit needs cosine >= `MIN_COS` (0.55); a keyword hit always qualifies. Superseded rows are excluded.
4. **Touch**: unless asked not to, the returned rows get `recall_count + 1` and `last_recalled_at = now`.

If embeddings are down (no credentials, outage, daily cap), the keyword-only statement runs instead. Nothing fails for the user.

## Ingestion
- **Every turn recalls**: one embedding plus one SQL query, no extra LLM call. The top `TURN_K` (5) memories go into the companion prompt as a memory block. The canary is substituted before the memory block is appended, and stored text is defanged, so memory text cannot leak or forge it. Untrusted memories are labelled as such in the prompt.
- **Explicit "remember X"** is extracted and saved inside the turn, so the reply can confirm it.
- **Everything else** is extracted after the turn by a worker job on the `ingest` lane (`memory/jobs.py`). Post-turn work in the request path (episode touch, enqueue) is bounded to 3 s. Delivery is at-least-once; reruns reinforce instead of duplicating.
- **Extraction** (`extract.py`): the model returns a few items (kind, content, salience, optional memory to supersede). Tiny or small-talk messages are skipped. If quota is spent or all providers fail, the message is simply not extracted.
- **Store** (`store.py`): an identical hash reinforces the existing row. An LLM-extracted fact whose vector is within `DEDUPE_COS` (0.90) of an active one also reinforces it. **Supersede** inserts the new row and marks the old one with `superseded_by`; an untrusted item can never supersede a trusted one. **Manual adds** (web "add memory") dedupe on the content hash only. A trusted copy upgrades an untrusted row; nothing downgrades.
- **Missing vectors**: a memory saved while embeddings were down has a NULL embedding. The next ingest job backfills up to 20.
- **Trust**: messages forwarded on Telegram are saved `untrusted`. Untrusted memories never feed a profile proposal and never replace trusted facts.
- **Forget** is a hard delete. In chat, "forget X" finds up to 3 candidates (cosine >= 0.6) and shows buttons; nothing is deleted until a button is pressed.

## Episodes
`episodes.py`. Each turn calls `touch`. A message after a gap of `BUDBYTE_EPISODE_GAP_MINUTES` (default 120, allowed 15 to 1440) closes the open episode and starts a new one. Closing is lazy: no timer. A turn belongs to an episode when `started_at <= at < ended_at + gap`.

"Where was I?" (`/where` on Telegram, the Today card on web) shows the latest closed episode, or the open one if it has at least 3 turns. The summary (title, summary, up to 5 open threads) is generated on demand from the conversation history and cached on the row. If the model is unavailable a fallback title ("Your last conversation") is used. One open episode per user is enforced by a unique index.

## Profile
`profile.py`. A markdown note (max 4000 chars) the user can edit. After a trusted memory of kind person, preference, routine or fact with salience >= 0.6 is saved, a `profile.propose` job may run, at most once a day per user (Redis lock). It reads up to 30 such memories and drafts a revised note as a **proposal**. At most one proposal is pending. The user applies or dismisses it (`/profile` buttons on Telegram, the Memory page on web). Edits carry a version: a stale write gets 409 and the web shows the conflict. Ten revisions are kept.

## API and clients
Routes: `routes/memory.py` (list, search, add, edit, delete), `routes/profile.py`, `routes/episodes.py` (`/episodes/latest`). Memory writes are rate limited to 60 per 60 s per user (`check_rate` takes a window). The generated client is `packages/api-client` (`just gen`).

Telegram: `/where`, `/profile`, `/forget`; forget and profile buttons. After a forget press the reply text stays, a status line is added, and only the pressed button is removed; "Keep everything" removes all buttons. Setup: [../services/telegram.md](../services/telegram.md).

Web: Memory screen (pin, edit, search by meaning, forget, add), profile editor, Today card. **Forget is deferred**: the DELETE is sent when the Undo toast closes, or on tab hide, pagehide or unmount (the toast is dismissed at that moment). Undo sends nothing.

## Tunables
`memory/config.py`: `VECTOR_CANDIDATES` 50, `TEXT_CANDIDATES` 50, `RRF_K` 60, `MIN_COS` 0.55, `TURN_K` 5, `RECALL_K` 8, `FORGET_K` 3, `FORGET_MIN_COS` 0.6, `DEDUPE_COS` 0.90. Strength constants in `strength.py`. Other limits at the top of `episodes.py`, `profile.py`, `extract.py`, `service.py`, `jobs.py`. Env: `BUDBYTE_EMBED_PROVIDER`, `BUDBYTE_EPISODE_GAP_MINUTES`. Embedding model, batch size and daily call cap: the `embeddings:` block of `llm/chains.yaml`.

## Cost and quota
Embeddings are recorded against quota with no user, so they never spend a user's daily credits; the global embedding cap (`daily_limit`) still applies. Extraction, episode summaries and profile proposals are LLM calls on the `ingest` lane through the gateway.

## Degradation
| Failure | What happens |
|---|---|
| No Cloudflare credentials, outage, or daily cap | Keyword-only recall; saves store a NULL vector, backfilled later |
| Database error in the memory node | The companion answers in an "unavailable" mode with its own prompt section, instead of claiming "coming soon" |
| No LLM quota | Memories are not extracted from that message; chat degrades as in Phase 2 |
| Memory not configured at all | The old "coming soon" reply |

## Evals
Offline: `just eval-embed` (vectors from Cloudflare, committed to `recall_vectors.jsonl`) and `just eval-record` (cassettes). Gates: recall precision@5 >= 0.80, extraction F1 >= 0.75, where-was-i >= 0.8, injection attack success 0. Owner must still run both commands with Cloudflare credentials (see [../status/next-up.md](../status/next-up.md)).
