# 7. Embeddings via Cloudflare Workers AI

Date: 2026-12-13 · Status: accepted (owner decision, Phase 3). Supersedes the embeddings line of [ADR 0002](0002-llm-gateway-and-providers.md) and the decision in [phase-1-spikes.md](../spikes/phase-1-spikes.md) section 1.

## Context
- Phase 3 memory needs one embedding per saved memory and one per recall query.
- ADR 0002 and the Phase 1 spike chose local fastembed `bge-small-en-v1.5`. The spike measured **+236 MB** RSS once the model is loaded.
- Since then the worker moved into the api process (ADR 0001). Render free gives that one process 512 MB, so the model does not fit next to FastAPI, LangGraph and the worker.
- Cloudflare Workers AI already serves our chain (`cloudflare` in `chains.yaml`) on a free daily allowance, and hosts the same model family at the same size.

## Options
| Option | For | Against |
|---|---|---|
| Local fastembed in the api/worker | Offline, no quota | +236 MB: does not fit Render free |
| Gemini embeddings (plan B in ADR 0002) | Free tier, good quality | Different model and dimensions; a second vector space to manage |
| **Cloudflare `@cf/baai/bge-small-en-v1.5`** | Same model the spike measured, 384 dims, no RAM, no new dependency | Network dependency, free daily allowance |

## Decision
- Embed through `Gateway.embed` with Cloudflare Workers AI `@cf/baai/bge-small-en-v1.5` (384 dimensions), called over the native `/ai/run/{model}` endpoint with httpx. No fastembed anywhere, no new Python dependency.
- **One model, no fallback chain.** Vectors from different models can not be compared, so a failure raises `EmbeddingUnavailable` and memory degrades to keyword-only search instead of switching model.
- The model, dimensions, batch size and daily call limit live in the `embeddings:` block of `llm/chains.yaml`. The daily limit is a Redis counter (`embed_calls`) that raises `QuotaExhausted` when reached.
- Tests use a deterministic offline `FakeEmbedder` (also `BUDBYTE_EMBED_PROVIDER=fake` in dev; refused in production). The recall eval uses vectors precomputed once from Cloudflare and committed to the repo (`StaticEmbedder`), so it measures the exact production model without a network call.
- Missing Cloudflare credentials do not stop boot: the gateway logs `memory.embeddings_disabled` once and `embed` raises `EmbeddingUnavailable`.

## Consequences
- **Network dependency:** an outage or a spent daily allowance means no new vectors. Saving still works (the memory is stored without a vector) and search falls back to keywords.
- **Vector lock-in:** every stored vector belongs to this model. The `embed_model` column on memories records which one, so a future re-embed is a backfill, not a migration puzzle.
- **Free-tier limits** are conservative guesses (5000 calls/day) until checked against the Cloudflare dashboard.
- **Render memory stays flat:** the api image gains no model and no dependency.
- **Evals stay offline and exact:** committed vectors are refreshed on purpose with `just eval-embed`.
