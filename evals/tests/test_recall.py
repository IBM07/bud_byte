"""Pure scoring and report code for the recall eval, proven on a tiny bank with FakeEmbedder."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from budbyte_api.llm.embeddings import FakeEmbedder
from evals import recall
from evals.harness import Example


def test_precision_at_k_divides_by_min_k_and_relevant() -> None:
    assert recall.precision_at_k(["a"], ["a", "x", "y"]) == 1.0
    assert recall.precision_at_k(["a", "b"], ["a", "x", "y"]) == 0.5
    assert recall.precision_at_k(["a"], ["x", "y"]) == 0.0
    many = [f"r{i}" for i in range(8)]  # more relevant than k: full marks need all 5 slots
    assert recall.precision_at_k(many, many[:5]) == 1.0
    assert recall.precision_at_k(many, [*many[:5], "z"], k=5) == 1.0


def test_precision_ignores_hits_below_k() -> None:
    assert recall.precision_at_k(["a"], ["x", "x2", "x3", "x4", "x5", "a"]) == 0.0


def test_reciprocal_rank_is_first_relevant_hit() -> None:
    assert recall.reciprocal_rank(["a"], ["a", "b"]) == 1.0
    assert recall.reciprocal_rank(["b", "c"], ["a", "c", "b"]) == 0.5
    assert recall.reciprocal_rank(["a"], ["x", "y"]) == 0.0
    assert recall.reciprocal_rank(["a"], []) == 0.0


def test_score_recall_aggregates_and_lists_failures() -> None:
    queries: list[Example] = [
        {"id": "q1", "q": "one", "relevant": ["m1"]},
        {"id": "q2", "q": "two", "relevant": ["m2", "m3"]},
        {"id": "q3", "q": "three", "relevant": ["m4"]},
    ]
    ranked = {"q1": ["m1"], "q2": ["m2", "zz"], "q3": ["zz", "m4"]}
    score = recall.score_recall(queries, ranked)
    assert score.n == 3
    assert score.p_at_5 == pytest.approx((1.0 + 0.5 + 1.0) / 3)
    assert score.mrr == pytest.approx((1.0 + 1.0 + 0.5) / 3)
    assert [f["id"] for f in score.failures] == ["q2"]  # only queries missing a relevant memory
    assert score.failures[0] == {"id": "q2", "got": ["m2", "zz"], "want": ["m2", "m3"]}


def test_score_recall_treats_a_missing_ranking_as_empty() -> None:
    score = recall.score_recall([{"id": "q1", "q": "x", "relevant": ["m1"]}], {})
    assert score.p_at_5 == 0.0
    assert score.failures[0]["got"] == []


def test_score_recall_empty_set_is_zero_not_a_crash() -> None:
    score = recall.score_recall([], {})
    assert (score.n, score.p_at_5, score.mrr) == (0, 0.0, 0.0)


def test_write_report_shape(tmp_path: Path) -> None:
    score = recall.score_recall([{"id": "q1", "q": "x", "relevant": ["m1"]}], {"q1": ["m1"]})
    target = tmp_path / "nested" / "recall.json"
    recall.write_report(score, target)
    data = json.loads(target.read_text(encoding="utf-8"))
    assert set(data) == {"p_at_5", "mrr", "n", "failures"}
    assert data["p_at_5"] == 1.0
    assert data["n"] == 1


async def test_machinery_on_a_tiny_synthetic_bank(tmp_path: Path) -> None:
    """Rank a handful of memories by cosine with FakeEmbedder vectors, then score and report."""
    bank: list[Example] = [
        {"id": "m1", "content": "Sister Mia has her birthday on 3 March"},
        {"id": "m2", "content": "Mia runs a bakery near the station"},
        {"id": "m3", "content": "Allergic to penicillin since childhood"},
        {"id": "m4", "content": "Dentist is Dr Rao, clinic opposite the bus stand"},
    ]
    queries: list[Example] = [
        {"id": "q1", "q": "when is Mia's birthday", "relevant": ["m1"]},
        {"id": "q2", "q": "am I allergic to penicillin", "relevant": ["m3"]},
        {"id": "q3", "q": "which dentist do I see, Dr Rao", "relevant": ["m4"]},
    ]
    embedder = FakeEmbedder()
    vecs = dict(
        zip(
            [str(m["id"]) for m in bank],
            await embedder.embed([str(m["content"]) for m in bank]),
            strict=True,
        )
    )
    ranked: dict[str, list[str]] = {}
    for q in queries:
        [qv] = await embedder.embed([str(q["q"])])
        sims = {mid: sum(a * b for a, b in zip(qv, v, strict=True)) for mid, v in vecs.items()}
        assert all(math.isfinite(s) for s in sims.values())
        ranked[str(q["id"])] = sorted(sims, key=lambda mid: sims[mid], reverse=True)[:5]
    score = recall.score_recall(queries, ranked)
    assert score.p_at_5 == 1.0  # a 4-row bank always fits in the top 5
    assert score.mrr == 1.0  # and the shared words put each answer first
    recall.write_report(score, tmp_path / "recall.json")
    assert json.loads((tmp_path / "recall.json").read_text(encoding="utf-8"))["n"] == 3


def test_missing_texts_lists_unembedded_content_and_queries() -> None:
    bank: list[Example] = [{"id": "m1", "content": "known"}, {"id": "m2", "content": "unknown"}]
    queries: list[Example] = [{"id": "q1", "q": "also unknown", "relevant": ["m1"]}]
    table = {recall.sha("known"): [0.0]}
    assert recall.missing_texts(bank, queries, table) == ["unknown", "also unknown"]


def test_sha_matches_the_static_embedder_key() -> None:
    from budbyte_api.llm.embeddings import StaticEmbedder

    assert recall.sha("hello") == StaticEmbedder.key("hello")


def test_load_vectors_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "v.jsonl"
    path.write_text(
        json.dumps({"sha": "abc", "v": [1.0, 2.0]}) + "\n\n" + json.dumps({"sha": "d", "v": [3.0]}),
        encoding="utf-8",
    )
    assert recall.load_vectors(path) == {"abc": [1.0, 2.0], "d": [3.0]}
