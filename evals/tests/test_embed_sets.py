"""The `just eval-embed` generator, with a fake embedder (never the real Cloudflare one)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from evals import embed_sets
from evals.harness import Example


class CountingEmbedder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def __call__(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [[float(len(t)), 1.0] for t in texts]


def test_collect_texts_dedupes_and_keeps_bank_then_queries() -> None:
    bank: list[Example] = [{"id": "m1", "content": "a"}, {"id": "m2", "content": "b"}]
    queries: list[Example] = [{"id": "q1", "q": "b", "relevant": ["m2"]}, {"id": "q2", "q": "c"}]
    assert embed_sets.collect_texts(bank, queries) == ["a", "b", "c"]


async def test_build_rows_sorted_by_sha_with_one_call_per_unique_text() -> None:
    embed = CountingEmbedder()
    rows = await embed_sets.build_rows(["zebra", "apple", "mango", "apple"], embed)
    assert [r["sha"] for r in rows] == sorted(r["sha"] for r in rows)
    assert len(rows) == 3
    assert sorted(t for call in embed.calls for t in call) == ["apple", "mango", "zebra"]
    by_sha = {r["sha"]: r["v"] for r in rows}
    assert by_sha[hashlib.sha256(b"apple").hexdigest()] == [5.0, 1.0]


async def test_build_rows_batches_requests() -> None:
    embed = CountingEmbedder()
    await embed_sets.build_rows([f"t{i}" for i in range(7)], embed, batch=3)
    assert [len(c) for c in embed.calls] == [3, 3, 1]


def test_render_is_one_compact_json_line_per_row_with_trailing_newline() -> None:
    body = embed_sets.render([{"sha": "a", "v": [1.0, 2.0]}, {"sha": "b", "v": [3.0]}])
    lines = body.splitlines()
    assert body.endswith("\n")
    assert json.loads(lines[0]) == {"sha": "a", "v": [1.0, 2.0]}
    assert " " not in lines[0]


async def test_write_vectors_rewrites_the_file(tmp_path: Path) -> None:
    sets = tmp_path
    (sets / "recall_bank.jsonl").write_text(
        json.dumps({"id": "m1", "content": "hello"}) + "\n", encoding="utf-8"
    )
    (sets / "recall.jsonl").write_text(
        json.dumps({"id": "q1", "q": "hi there", "relevant": ["m1"]}) + "\n", encoding="utf-8"
    )
    out = sets / "recall_vectors.jsonl"
    out.write_text("stale\n", encoding="utf-8")
    n = await embed_sets.write_vectors(CountingEmbedder(), sets)
    assert n == 2
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert [r["sha"] for r in rows] == sorted(r["sha"] for r in rows)
