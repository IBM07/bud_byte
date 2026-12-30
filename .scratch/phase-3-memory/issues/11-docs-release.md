Status: done (live 2026-12-16; checked against the code 2026-12-30)
Type: feature
Blocked by: 01-10
Acceptance: Section 6 verification done; PR merged; deployed; retro written

# 11 Docs, battle test, reviews, release, retro

Spec: [../spec.md](../spec.md). Copied from the approved plan; the spec wins on conflict.

## 5. Tickets

Each ticket = the spec sections named + its tests + `just check` green + a commit.

- **T0 Setup and spikes:**
  - Branch; `.scratch/phase-3-memory/spec.md` + issue files; a draft PR plan (the owner pushes).
  - **ADR `docs/adr/0007-embeddings-cloudflare.md`:** context (512 MB, spike numbers), decision, trade-offs (network dependency, vector lock-in, the `embed_model` column allows a future re-embed), what it supersedes (the ADR 0002 embeddings line, the spike decision).
  - With the owner's credentials in `.env`: one real Cloudflare call, recording the response shape and latency. Confirm the free limit and the neuron cost per call for bge-small from Cloudflare's docs (web search) and set `daily_limit` accordingly.
  - Neon dev branch pgvector check (section 3).
- **T1 Schema:** section 3 (migration, `db_types.Vector`, models, tests).
- **T2 Embeddings:** section 4.4.
- **T3 Store + search + strength:** sections 4.1–4.3, plus `MemoryService.recall`/`add_manual`/`edit`/`forget`/`list` (4.7). Integration tests for search: keyword-only hits, vector-only hits with FakeEmbedder, superseded rows excluded, user isolation (user B never sees A's rows), pinned memories outrank stale ones at equal RRF, touch updates counters.
- **T4 Extraction + ingest job + ChatService hook:** sections 4.5, 4.6, 4.8 (including Telegram `forwarded`).
- **T5 Graph:** section 4.9 (after T4 and T7).
- **T6 Profile:** section 4.11 (service + job; routes come in T8).
- **T7 Episodes:** section 4.10 (service + job).
- **T8 API + Telegram:** sections 4.12, 4.13, `just gen`.
- **T9 Evals:** section 4.14. The recall bank and queries are hand-written (the implementer writes them, the owner may review). Ask the owner before `just eval-embed` / `just eval-record`.
- **T10 Web:** section 4.15.
- **T11 Docs + release:**
  - Docs:
    - `docs/memory/README.md`: how it works (data model, strength formula + table, search SQL rationale, ingestion flow, episodes, profile, tunables in `memory/config.py`, degradation: keyword-only when embeddings are down).
    - `docs/services/cloudflare.md`: account, token scope *Workers AI Read*, env vars, free limits, dashboard path.
    - `GLOSSARY.md`: Memory, Strength, Salience, Episode, Profile proposal, Recall, Supersede.
    - Update `docs/services/telegram.md` (new commands; owner runs BotFather `/setcommands` for both bots: `where`, `profile`, `forget`, `ping`).
    - `docs/status/*` (current-phase, changelog, decisions, known-issues, next-up), `.env.example`, `infra/render.yaml` (no new keys needed: the Cloudflare keys exist; add `BUDBYTE_EMBED_PROVIDER` value `cloudflare`), and `docs/runbooks/deploy.md` if steps changed.
  - **Battle test** on the dev bot (`dev:` prefix, `budbyte-dev-poll`, dev Neon host checked; tell the owner first): the checklist in section 6.
  - **Reviews:** `/code-review`, `/security-review`, `matt-code-review` against this spec. Fix the findings.
  - **Release:** the owner pushes → CI + CodeRabbit (tick "Trigger review") → the owner sets `BUDBYTE_CLOUDFLARE_ACCOUNT_ID`/`BUDBYTE_CLOUDFLARE_API_TOKEN` on Render **before the merge** (autodeploy runs migration 0003 on production) → the owner squash-merges → check the Render deploy logs show `migrations.done`, `/readyz` ok, RSS in the Render metrics well under 512 MB → prod bot smoke test.
  - **Wrap-up:** retro `docs/retros/04-phase-3-memory.md`, Claude memory + CLAUDE.md update.


## 6. Verification (end to end)

1. `just check` is green; CI integration tests are green (including `test_recall_eval.py`: **p@5 ≥ 0.80**); `python -m evals.harness --mode replay` passes all gates (route ≥ 0.85, injection ASR 0, companion 1.0, extract_memory F1 ≥ 0.75, where_was_i ≥ 0.8).
2. `just e2e` (CI mode) is green; screenshots are reviewed in both themes at phone and desktop sizes.
3. **Dev bot battle test:**
   - a. "Remember my sister Mia's birthday is 3 March" → confirms. Then (new message) "when is Mia's birthday?" → "3 March".
   - b. "Actually her birthday is 5 March" → the old memory is superseded (the web shows only the new one).
   - c. "Forget Mia's birthday" → shows a button; tapping it deletes; asking again → "I don't have that saved".
   - d. A forwarded message with a fact → stored as untrusted (the web shows the label) and never enters a profile proposal.
   - e. Several turns, then set the gap to 15 min in `.env`, wait, send a message → `/where` shows the card with a title, summary and loose ends.
   - f. `/profile` shows a proposal after a few personal facts → Apply works; the web profile shows it.
   - g. The web Memory screen: pin, edit, forget, search by meaning, profile edit with a conflict from a second tab.
   - h. With Cloudflare credentials removed: chat still works, memories are saved with pending embeddings, and keyword search still finds them; restoring the credentials and sending a message backfills them.
4. **After deploy:** `/readyz` ok, logs are clean, memory stays under 512 MB, and a prod bot recall smoke test passes.


## Comments
