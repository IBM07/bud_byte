"""Dataset integrity for the recall sets, and vector coverage once `just eval-embed` has run."""

from __future__ import annotations

from collections import Counter

import pytest

from evals import recall
from evals.harness import EVALS_DIR, Example, load_set

SETS = EVALS_DIR / "sets"
VECTORS = SETS / "recall_vectors.jsonl"


def test_recall_vectors_cover_every_bank_and_query_text() -> None:
    if not VECTORS.exists():
        pytest.skip("recall vectors missing: run `just eval-embed`")
    missing = recall.missing_texts(
        load_set("recall_bank"), load_set("recall"), recall.load_vectors(VECTORS)
    )
    assert not missing, (
        f"{len(missing)} texts have no vector (run `just eval-embed`): {missing[:3]}"
    )


def test_bank_shape() -> None:
    bank = load_set("recall_bank")
    assert 140 <= len(bank) <= 170
    assert len({m["id"] for m in bank}) == len(bank)
    assert len({m["content"] for m in bank}) == len(bank)
    for m in bank:
        assert m["kind"] in {"fact", "preference", "person", "place", "routine"}
        assert 1 <= len(str(m["content"])) <= 500
        assert isinstance(m["days_ago"], int)
        assert m["days_ago"] >= 0
        assert isinstance(m["recall_count"], int)
        assert 0.0 <= float(m["salience"]) <= 1.0
        assert isinstance(m["pinned"], bool)


def test_queries_reference_real_bank_rows_and_are_not_the_memory_text() -> None:
    bank = {str(m["id"]): m for m in load_set("recall_bank")}
    queries: list[Example] = load_set("recall")
    assert 45 <= len(queries) <= 60
    assert len({q["id"] for q in queries}) == len(queries)
    for q in queries:
        assert q["relevant"], q["id"]
        assert all(r in bank for r in q["relevant"]), q["id"]
        assert all(str(q["q"]).lower() != str(bank[r]["content"]).lower() for r in q["relevant"])


def test_queries_include_supersede_style_paraphrases() -> None:
    kinds = Counter(q.get("style") for q in load_set("recall"))
    assert kinds["paraphrase"] >= 15
    assert kinds["keyword"] >= 10
    assert kinds["chatty"] >= 10
