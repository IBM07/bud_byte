Status: done (round 3, 2026-12-30)
Type: bug
Blocked by: none

# Phase 3 findings from the Phase 4 code review (2026-12-27)

All are in code that is already live. Found by reading, not reproduced. Not part of Phase 4 batch 1.

1. ~~Fixed 2026-12-27 on the Phase 4 branch~~ **A new fact can be dropped as a duplicate** (`memory/store.py`, `_store_one`): two facts within 0.90 cosine that differ only in a number ("gym locker 1234", "work locker 5678") merge, and the buddy still says it saved the new one. Don't merge by vector when numbers, names or dates differ. Do this one first: it loses data.
2. **Correcting a pinned memory unpins it** (`memory/store.py`, supersede and merge paths): carry `pinned` over to the new row.
3. **Only half of a long profile is read** (`graphs/memory.py`, `PROFILE_CHARS` 2000; users can save 4000).
4. **Profile proposals fail for long profiles** (`memory/profile.py`, `max_tokens` 900 for up to 4000 characters of JSON).
5. **A dismissed suggestion can come back** although the toast says it won't (`profile-panel.tsx`, `ProfileService.propose`).
6. **Editing the profile leaves a pending suggestion that can only fail** with 409 (`profile-panel.tsx`).
7. **Slow replies when Cloudflare embeddings hang** (`llm/embeddings.py`: 10 s timeout, no cooldown; the reranker uses 3 s).
8. ~~Fixed 2026-12-27 on the Phase 4 branch~~ **The Evals workflow skips `memory/**` changes** (`.github/workflows/evals.yml` path filters).

## Comments
- 2026-12-27: item 1: look-alikes merge only when the new text adds no number, date or name (`adds_details` in `memory/store.py`). A name ending in "s" as the first word ("Chris likes tea") is still read as a verb.
- 2026-12-30: items 2 to 7 fixed on `fix/live-issues-3`, each with a test that failed first (item 2's needs a database: it passed on the dev branch and runs in CI).
