# 8. Ambient recall through a reranker gate

Date: 2026-12-16 · Status: accepted (owner decision, Phase 3 follow-up). Builds on [ADR 0007](0007-embeddings-cloudflare.md).

## Context
- Every ordinary chat turn added the top 5 hybrid-search memories to the companion prompt ("ambient recall"). A plain "hi" got "How's your jasmine tea today?".
- The vector cut-off `MIN_COS = 0.55` does not separate topics with bge-small: unrelated short texts score about 0.6 to 0.74, so raising it would also drop real paraphrase matches.
- Users of ChatGPT memory complain about the same thing (old facts brought up out of place). Zep and Mem0 rerank before they inject memories. The BGE model card advises a reranker on top of the embedding model for relevance.
- Phase 4 (proactive nudges and check-ins) is a separate feature and stays: this ADR only stops *accidental* memory mentions in replies.

## Options
| Option | For | Against |
|---|---|---|
| Raise `MIN_COS` | No new call | bge-small scores cannot tell topics apart; loses real matches |
| LLM judge per turn | Smart | A second LLM call per turn; spends the shared free LLM budget; slow |
| Learned gate ("should I retrieve?") | Research-grade | Needs training data we do not have |
| **Cross-encoder reranker + threshold** | Free (Cloudflare `@cf/baai/bge-reranker-base`, ~0.01 neuron a call), scores each pair jointly, same token as embeddings | One more network call (0.6 to 1.3 s) |

## Decision
- Pure small talk (greetings, thanks, "brb", "hey there buddy") recalls nothing (`is_small_talk`).
- Otherwise fetch 8 hybrid-search candidates, rerank them against the message with `Gateway.rerank`, and keep at most 3 with a score of at least `AMBIENT_MIN_SCORE` (0.01). Only kept memories count as recalled.
- **Fail safe:** if the reranker is unavailable, cooling off or over its cap, the turn gets no memories, never unranked ones.
- The prompt labels ambient memories "possibly relevant: use one only if the message is about it", and the `@chat` section forbids bringing up a memory on small talk.
- Caps live in the `rerank:` block of `llm/chains.yaml` (5000 calls a day, 500 per user). Explicit recall, forget and where-was-i are unchanged.
- An eval gates it: `evals/sets/ambient.jsonl` (60 messages: small talk, unrelated, related) with recorded real reranker scores (`just eval-rerank`). The CI test runs the production `MemoryService.ambient` on pgvector and requires false surfacing <= 5% and hit rate >= 80%. Calibration: 0.01 gave 5% / 90% on each message's 8 nearest memories with no cosine floor, which is stricter than real search.

## Consequences
- Chat turns that are not small talk take 0.6 to 1.3 s longer (the rerank call, 3 s timeout).
- A Cloudflare outage means no ambient memories, which is the safe failure. Explicit "what do I…" questions still work.
- Neuron cost is negligible against the 10k-a-day free allowance.
- Re-calibrate (`just eval-embed`, `just eval-rerank`, then the threshold) if the embedding or reranker model changes.
