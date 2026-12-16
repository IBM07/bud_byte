"""Regenerate `evals/sets/ambient_scores.jsonl` with the REAL reranker (ADR 0008).

`just eval-rerank` (`python -m evals.rerank_sets`) scores every ambient eval message against
EVERY bank memory with Cloudflare bge-reranker-base, so whichever candidates the hybrid search
returns in CI, their scores are on file and the eval needs no network. Cost is tiny (about 60
messages x 144 memories x ~20 tokens, well under 100 neurons) but it is real provider quota:
run it on purpose, after the ambient or bank sets change.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path

from evals.ambient import render_scores
from evals.harness import EVALS_DIR, Example, load_set

BATCH = 48
Rerank = Callable[[str, list[str]], Awaitable[list[float]]]


async def score_rows(
    bank: Sequence[Example], queries: Sequence[Example], rerank: Rerank, *, batch: int = BATCH
) -> list[tuple[str, dict[str, float]]]:
    ids = [str(m["id"]) for m in bank]
    texts = [str(m["content"]) for m in bank]
    rows: list[tuple[str, dict[str, float]]] = []
    for q in queries:
        message = str(q["q"])
        scores: dict[str, float] = {}
        for start in range(0, len(texts), batch):
            chunk = texts[start : start + batch]
            got = await rerank(message, chunk)
            if len(got) != len(chunk):
                raise ValueError("reranker returned the wrong number of scores")
            scores.update(zip(ids[start : start + batch], got, strict=True))
        rows.append((message, scores))
    return rows


async def write_scores(rerank: Rerank, sets_dir: Path) -> int:
    bank = load_set("recall_bank", sets_dir)
    queries = load_set("ambient", sets_dir)
    rows = await score_rows(bank, queries, rerank)
    out = sets_dir / "ambient_scores.jsonl"
    out.write_text(render_scores(rows), encoding="utf-8", newline="\n")
    return len(rows)


async def _main() -> int:
    import httpx

    from budbyte_api.llm.chains import load_chains
    from budbyte_api.llm.rerank import CloudflareReranker
    from budbyte_api.settings import Settings, secret

    settings = Settings()
    token = secret(settings.cloudflare_api_token)
    account = settings.cloudflare_account_id
    if not token or not account:
        print("BUDBYTE_CLOUDFLARE_ACCOUNT_ID / BUDBYTE_CLOUDFLARE_API_TOKEN are not set")
        return 1
    async with httpx.AsyncClient() as http:
        # The client directly, not Gateway.rerank: the gateway caps one call at max_contexts.
        reranker = CloudflareReranker(http, account, token, load_chains().rerank.model.model)
        n = await write_scores(reranker.rerank, EVALS_DIR / "sets")
    print(f"wrote rerank scores for {n} messages to evals/sets/ambient_scores.jsonl")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
