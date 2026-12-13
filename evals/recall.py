"""Recall eval maths (spec 4.14): precision@5, MRR, the report file and vector coverage.

Pure functions, so they are unit-tested without Postgres; the pgvector-backed ranking itself
lives in `services/api/tests/test_recall_eval.py`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evals.harness import Example

K = 5


def sha(text: str) -> str:
    """Same key as `StaticEmbedder.key`: sha256 of the utf-8 text."""
    return hashlib.sha256(text.encode()).hexdigest()


def precision_at_k(relevant: Sequence[str], got: Sequence[str], k: int = K) -> float:
    """|relevant ∩ top-k| / min(k, |relevant|): full marks need every relevant row when few."""
    if not relevant:
        return 0.0
    hits = len(set(relevant) & set(got[:k]))
    return hits / min(k, len(relevant))


def reciprocal_rank(relevant: Sequence[str], got: Sequence[str]) -> float:
    wanted = set(relevant)
    for rank, item in enumerate(got, start=1):
        if item in wanted:
            return 1.0 / rank
    return 0.0


@dataclass(frozen=True, slots=True)
class RecallScore:
    p_at_5: float
    mrr: float
    n: int
    failures: list[dict[str, Any]]


def score_recall(queries: Sequence[Example], ranked: Mapping[str, Sequence[str]]) -> RecallScore:
    """``ranked`` maps query id to bank ids, best first. A query is a failure when any of its
    relevant rows is missing from the top 5."""
    precisions: list[float] = []
    ranks: list[float] = []
    failures: list[dict[str, Any]] = []
    for q in queries:
        qid = str(q["id"])
        want = [str(r) for r in q["relevant"]]
        got = list(ranked.get(qid, []))
        p = precision_at_k(want, got)
        precisions.append(p)
        ranks.append(reciprocal_rank(want, got))
        if p < 1.0:
            failures.append({"id": qid, "got": got, "want": want})
    n = len(precisions)
    if n == 0:
        return RecallScore(0.0, 0.0, 0, [])
    return RecallScore(sum(precisions) / n, sum(ranks) / n, n, failures)


def write_report(score: RecallScore, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "p_at_5": score.p_at_5,
        "mrr": score.mrr,
        "n": score.n,
        "failures": score.failures,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def load_vectors(path: Path) -> dict[str, list[float]]:
    table: dict[str, list[float]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            table[str(row["sha"])] = [float(x) for x in row["v"]]
    return table


def missing_texts(
    bank: Sequence[Example], queries: Sequence[Example], table: Mapping[str, Sequence[float]]
) -> list[str]:
    """Bank contents and queries that have no vector yet (the file needs `just eval-embed`)."""
    texts = [str(m["content"]) for m in bank] + [str(q["q"]) for q in queries]
    return [t for t in texts if sha(t) not in table]
