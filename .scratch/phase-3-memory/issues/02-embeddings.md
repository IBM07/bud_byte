Status: done
Type: feature
Blocked by: 01
Acceptance: Tests in section 4.4 pass; ADR 0007 written; just check green

# 02 Embedder, Gateway.embed, settings, ADR 0007

Spec: [../spec.md](../spec.md). Copied from the approved plan; the spec wins on conflict.

**Ticket notes:** Also write docs/adr/0007-embeddings-cloudflare.md (context: Render free 512 MB, Phase 1 spike +236 MB for fastembed; decision: Cloudflare Workers AI @cf/baai/bge-small-en-v1.5, no fastembed anywhere, FakeEmbedder for tests, committed Cloudflare vectors for the recall eval; trade-offs: network dependency, vector lock-in (embed_model column enables a future re-embed), keyword-only degradation; supersedes the embeddings line of ADR 0002 and the decision in docs/spikes/phase-1-spikes.md section 1 (add a one-line 'Superseded by ADR 0007' note in both). Follow the format of docs/adr/0004-thin-llm-gateway.md. No real Cloudflare call: credentials are not set yet; everything is tested with httpx.MockTransport.

### 4.4 Embeddings: `llm/embeddings.py` + `Gateway.embed`
- In `llm/chains.yaml`, add a top-level `embeddings:` block, parsed by a new `EmbedConfig` field on `ChainConfig` (keep `extra="forbid"` and add the field):
  ```yaml
  embeddings:
    model: "cloudflare/@cf/baai/bge-small-en-v1.5"
    dims: 384
    max_batch: 50
    daily_limit: 5000   # calls/day, conservative; Cloudflare free = 10k neurons/day (verify in T0)
  ```
- `class Embedder(Protocol): model: str; dims: int; async def embed(self, texts: list[str]) -> list[list[float]]`
- `CloudflareEmbedder(http: httpx.AsyncClient, account_id: str, token: str, model: str)`: calls `POST https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}` with JSON `{"text": [...]}` and `Authorization: Bearer <token>`. The response is `{"success": true, "result": {"shape": [n, 384], "data": [[...], ...]}}`. Map errors with the existing `providers.raise_for_status` / `_map_transport_errors` (`RateLimited`, `ServerError`, `Timeout`, `AuthError`, `BadResponse`). Validate the shape and that each vector has `dims` finite floats, else `BadResponse`. Truncate each input to 2000 characters (bge-small caps at 512 tokens). Timeout 10 s.
- `FakeEmbedder(dims=384)`: deterministic and offline. Lowercase, split into `\w+` tokens, drop a tiny stopword set, hash each token AND each character trigram with `blake2b` into a bucket index and a sign, sum, then L2-normalise. Same text gives the same vector, and shared words give high cosine. Used by every unit/integration test and by `BUDBYTE_EMBED_PROVIDER=fake` in dev.
- `StaticEmbedder(table: dict[str, list[float]])`: keyed by `sha256(text)`. It raises `KeyError` with a message naming `just eval-embed` when a key is missing. Used only by the recall eval.
- `Gateway.embed(texts, *, user_id: str | None, lane: Lane) -> EmbedResult(vectors, model, provider)`:
  - Batch by `max_batch`.
  - Check a Redis daily counter (`keys.embed_calls(day)`, `INCR` + `EXPIRE 2d`) against `daily_limit`; if the limit is reached, raise `QuotaExhausted("no_llm", next_utc_midnight)`.
  - Reuse the gateway's cooldown helpers (`_cooling` / `_set_cooldown`) for provider+model on 429.
  - There is **no fallback chain:** one model only, because vectors from different models can't be compared. Any failure raises `EmbeddingUnavailable` (a new exception in `llm/types.py`).
  - Record usage with `quota.record(provider="cloudflare", model=..., usage=Usage(prompt_tokens=sum(len(t)//4)), byok=False)`.
  - Add `embed` to the `LLMGateway` Protocol (additive).
- **Settings** (`settings.py`): `embed_provider: Literal["cloudflare", "fake"] = "cloudflare"`. A validator: in `environment == "production"`, `fake` is forbidden. If `cloudflare` is selected but `cloudflare_account_id`/`cloudflare_api_token` is missing, boot still works: log `memory.embeddings_disabled` once, and the embedder raises `EmbeddingUnavailable`, so memory degrades to keyword-only search. Add `.env.example` lines.
- `RedisKeys`: add `embed_calls(day)`, `profile_propose_lock(user_id)`. Add tests in `test_redis_keys.py` (prefix applied).

**Tests (T2):**
- `CloudflareEmbedder` against `httpx.MockTransport`: a good response; a 429 → `RateLimited`; a wrong shape → `BadResponse`; NaN → `BadResponse`; the URL, auth header and body are exact.
- `FakeEmbedder`: deterministic; unit norm; cos(same text) = 1; cos("sister Mia birthday", "Mia's birthday") > cos("sister Mia birthday", "grocery list").
- `Gateway.embed`: batching (120 texts → 3 calls), the daily limit raises `QuotaExhausted`, a cooldown skips the provider, failure → `EmbeddingUnavailable`.
- `ChainConfig` rejects a missing or invalid `embeddings` block.


## Comments
