# Cloudflare Workers AI (embeddings, reranker + last-resort chat fallback)

**Status: needs the owner's credentials** (task U5 in [../status/blocked-on-user.md](../status/blocked-on-user.md)). Memory needs them before the Phase 3 merge: see [../status/next-up.md](../status/next-up.md).

Workers AI does two jobs here:
1. **Memory embeddings** (Phase 3, [ADR 0007](../adr/0007-embeddings-cloudflare.md)): model `@cf/baai/bge-small-en-v1.5`, 384 dimensions, native endpoint `https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/baai/bge-small-en-v1.5`.
2. Last step of the chat chains (OpenAI-compatible endpoint `.../ai/v1`).
3. **Ambient recall reranker** ([ADR 0008](../adr/0008-ambient-recall-reranker.md)): model `@cf/baai/bge-reranker-base`, same token and account. `POST .../ai/run/@cf/baai/bge-reranker-base` with `{"query", "contexts": [{"text"}]}` returns `result.response: [{"id", "score"}]`, sorted best first, scores already in 0..1. Spike 2026-12-16 (dev token, never printed): about 0.01 neuron a call, 0.6 to 1.3 s cold; "hi" vs "Likes jasmine tea" 0.0002, "ugh I really need a cup of tea" 0.106, "what tea do I like?" 0.326. Caps: the `rerank:` block of `llm/chains.yaml`. Eval scores are recorded with `just eval-rerank`.

How memory uses the embeddings: [../memory/README.md](../memory/README.md).

## No card needed
Sign-up uses an email address only. The free plan has a daily allowance and no payment method. Cloudflare's pricing page does not spell out "no card", so treat this as expected, not guaranteed: if any step asks for a card, stop and tell Claude.

## Sign up (free)
1. Create a free account at dash.cloudflare.com (email verification). Skip adding a domain and any paid plan.
2. Copy your **Account ID** (dashboard sidebar, or Workers & Pages overview).
3. My Profile, API Tokens, Create Token. Use the **Workers AI** template, which grants **Account, Workers AI, Read** and **Edit** (Cloudflare requires both to run models). Nothing else. Include only your own account.
4. Copy the token once.

## Env vars
| Variable | Value |
|---|---|
| `BUDBYTE_CLOUDFLARE_ACCOUNT_ID` | the Account ID |
| `BUDBYTE_CLOUDFLARE_API_TOKEN` | the token |
| `BUDBYTE_EMBED_PROVIDER` | `cloudflare` (default in `.env.example` and `infra/render.yaml`). `fake` is an offline hash embedder for dev and tests; production refuses it. |

Set them in `.env` (dev) and `.env.prod` plus the Render dashboard (production). Without them the api still boots: it logs `memory.embeddings_disabled` once and memory falls back to keyword search.

## Free limits
- **10,000 neurons per day, free.** Resets daily at 00:00 UTC. Source: https://developers.cloudflare.com/workers-ai/platform/pricing/ (read 2026-12-13).
- `@cf/baai/bge-small-en-v1.5` costs **1,841 neurons per million input tokens** (same page). One short memory or query is a few dozen tokens, so a call costs a tiny fraction of a neuron-million; the 10k allowance is far above what one user needs. Chat fallback calls share the same allowance.
- Our own cap: `embeddings.daily_limit: 5000` calls per UTC day in `services/api/src/budbyte_api/llm/chains.yaml` (a Redis counter). It is a conservative guess; check actual use in the dashboard (Workers AI page) after the first real days. When it trips, memory degrades to keyword search; saved memories get their vectors later.
- Embeddings are recorded against quota with no user, so they never spend a user's daily credits.

## Privacy
Cloudflare states it does not train on customer prompts for Workers AI (check their current terms before relying on it).

## How Claude verifies
One tiny `POST https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/baai/bge-small-en-v1.5` with the token: HTTP 200 and shape `[1, 384]` (dev token checked 2026-12-16). A read-only call would not prove it can run models. Token never printed. The recall eval vectors are made once with `just eval-embed` (needs these credentials).
