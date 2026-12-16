"""Ambient recall eval maths and the `just eval-rerank` recorder (fake reranker, no network)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evals import ambient, rerank_sets
from evals.harness import Example, load_set

BANK: list[Example] = [
    {"id": "m1", "content": "Likes jasmine tea"},
    {"id": "m2", "content": "Sister is Mia"},
]
QUERIES: list[Example] = [
    {"id": "a1", "q": "hi", "relevant": [], "style": "small_talk"},
    {"id": "a2", "q": "plan my week", "relevant": [], "style": "unrelated"},
    {"id": "a3", "q": "need tea", "relevant": ["m1"], "style": "related"},
    {"id": "a4", "q": "mia gift", "relevant": ["m2"], "style": "related"},
]


def test_score_counts_surfacing_on_negatives_and_hits_on_related() -> None:
    score = ambient.score_ambient(QUERIES, {"a1": [], "a2": ["m2"], "a3": ["m2", "m1"], "a4": []})
    assert score.false_surface_rate == 0.5
    assert score.hit_rate == 0.5
    assert (score.n_negative, score.n_related) == (2, 2)
    assert {f["id"]: f["kind"] for f in score.failures} == {"a2": "surfaced", "a4": "missed"}


def test_report_has_the_expected_keys(tmp_path: Path) -> None:
    out = tmp_path / "r" / "ambient.json"
    ambient.write_report(ambient.score_ambient(QUERIES, {}), out)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert set(data) == {"false_surface_rate", "hit_rate", "n_negative", "n_related", "failures"}


async def test_recorded_scores_round_trip_into_a_static_reranker(tmp_path: Path) -> None:
    async def rerank(query: str, texts: list[str]) -> list[float]:
        return [0.9 if "tea" in query and "tea" in t else 0.001 for t in texts]

    rows = await rerank_sets.score_rows(BANK, QUERIES, rerank, batch=1)
    path = tmp_path / "ambient_scores.jsonl"
    path.write_text(ambient.render_scores(rows), encoding="utf-8")
    assert ambient.missing_messages(path, QUERIES) == []
    assert ambient.missing_messages(path, [{"id": "x", "q": "new one"}]) == ["new one"]
    static = ambient.reranker_for(path, BANK, QUERIES)
    assert await static.rerank("need tea", ["Likes jasmine tea", "Sister is Mia"]) == [0.9, 0.001]


async def test_score_rows_batches_and_checks_lengths() -> None:
    calls: list[int] = []

    async def rerank(query: str, texts: list[str]) -> list[float]:
        calls.append(len(texts))
        return [0.5] * len(texts)

    await rerank_sets.score_rows(BANK, QUERIES[:1], rerank, batch=1)
    assert calls == [1, 1]

    async def short(query: str, texts: list[str]) -> list[float]:
        return []

    with pytest.raises(ValueError, match="wrong number"):
        await rerank_sets.score_rows(BANK, QUERIES[:1], short)


def test_ambient_set_is_balanced_and_points_at_real_memories() -> None:
    queries = load_set("ambient")
    bank_ids = {str(m["id"]) for m in load_set("recall_bank")}
    styles = [str(q["style"]) for q in queries]
    assert styles.count("small_talk") >= 15
    assert styles.count("unrelated") >= 15
    assert styles.count("related") >= 15
    for q in queries:
        assert bool(q["relevant"]) == (q["style"] == "related"), q["id"]
        assert set(map(str, q["relevant"])) <= bank_ids, q["id"]
    assert len({str(q["id"]) for q in queries}) == len(queries)
