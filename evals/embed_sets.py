"""Regenerate `evals/sets/recall_vectors.jsonl` with the REAL embedding model.

`just eval-embed` (`python -m evals.embed_sets`) embeds every bank content and query (the recall
and ambient sets) through `Gateway.embed` (Cloudflare Workers AI bge-small, ADR 0007) and
rewrites the file sorted by sha,
so the recall eval measures the production model without any network in CI. It uses real
provider quota: run it only on purpose, after the sets change.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any

from evals.harness import EVALS_DIR, Example, load_set
from evals.recall import sha

BATCH = 50
Embed = Callable[[list[str]], Awaitable[list[list[float]]]]


def collect_texts(bank: Sequence[Example], queries: Sequence[Example]) -> list[str]:
    """Unique texts in first-seen order: bank contents, then queries."""
    seen: dict[str, None] = {}
    for text in [str(m["content"]) for m in bank] + [str(q["q"]) for q in queries]:
        seen.setdefault(text, None)
    return list(seen)


async def build_rows(
    texts: Sequence[str], embed: Embed, *, batch: int = BATCH
) -> list[dict[str, Any]]:
    unique = list(dict.fromkeys(texts))
    rows: list[dict[str, Any]] = []
    for start in range(0, len(unique), batch):
        chunk = unique[start : start + batch]
        vectors = await embed(chunk)
        if len(vectors) != len(chunk):
            raise ValueError("embedder returned the wrong number of vectors")
        rows.extend({"sha": sha(t), "v": v} for t, v in zip(chunk, vectors, strict=True))
    return sorted(rows, key=lambda r: str(r["sha"]))


def render(rows: Sequence[dict[str, Any]]) -> str:
    return "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)


async def write_vectors(embed: Embed, sets_dir: Path) -> int:
    bank = load_set("recall_bank", sets_dir)
    queries = load_set("recall", sets_dir)
    if (sets_dir / "ambient.jsonl").exists():  # ambient eval messages search the same bank
        queries = [*queries, *load_set("ambient", sets_dir)]
    rows = await build_rows(collect_texts(bank, queries), embed)
    (sets_dir / "recall_vectors.jsonl").write_text(render(rows), encoding="utf-8", newline="\n")
    return len(rows)


async def _main() -> int:
    from budbyte_api.queue import Lane
    from evals.live import build_live_gateway

    gateway = build_live_gateway()

    async def embed(texts: list[str]) -> list[list[float]]:
        return (await gateway.embed(texts, user_id=None, lane=Lane.EVAL)).vectors

    try:
        n = await write_vectors(embed, EVALS_DIR / "sets")
    finally:
        await gateway.aclose()
    print(f"wrote {n} vectors to evals/sets/recall_vectors.jsonl")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
