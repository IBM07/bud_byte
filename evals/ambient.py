"""Ambient recall eval maths (ADR 0008): does an ordinary chat turn surface the right memories,
and nothing on small talk or unrelated chat?

Pure functions, unit-tested without Postgres. The pgvector + reranker pipeline lives in
`evals/recall_db.py::run_ambient_eval`; the real rerank scores are recorded once by
`just eval-rerank` into `evals/sets/ambient_scores.jsonl`.

- ``false_surface_rate``: share of small-talk and unrelated messages that surface ANY memory.
- ``hit_rate``: share of related messages where at least one relevant memory is kept.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from budbyte_api.llm.rerank import StaticReranker
from evals.harness import Example
from evals.recall import sha

FALSE_SURFACE_MAX = 0.05
HIT_RATE_MIN = 0.80


@dataclass(frozen=True, slots=True)
class AmbientScore:
    false_surface_rate: float
    hit_rate: float
    n_negative: int
    n_related: int
    failures: list[dict[str, Any]]


def score_ambient(queries: Sequence[Example], kept: Mapping[str, Sequence[str]]) -> AmbientScore:
    """``kept`` maps message id to the bank ids that reached the buddy."""
    surfaced = hits = n_neg = n_rel = 0
    failures: list[dict[str, Any]] = []
    for q in queries:
        qid = str(q["id"])
        got = list(kept.get(qid, []))
        want = [str(r) for r in q["relevant"]]
        if want:
            n_rel += 1
            if set(want) & set(got):
                hits += 1
            else:
                failures.append({"id": qid, "kind": "missed", "got": got, "want": want})
        else:
            n_neg += 1
            if got:
                surfaced += 1
                failures.append({"id": qid, "kind": "surfaced", "got": got})
    return AmbientScore(
        false_surface_rate=surfaced / n_neg if n_neg else 0.0,
        hit_rate=hits / n_rel if n_rel else 0.0,
        n_negative=n_neg,
        n_related=n_rel,
        failures=failures,
    )


def write_report(score: AmbientScore, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "false_surface_rate": score.false_surface_rate,
        "hit_rate": score.hit_rate,
        "n_negative": score.n_negative,
        "n_related": score.n_related,
        "failures": score.failures,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _recorded(path: Path) -> dict[str, dict[str, float]]:
    """One line per message: ``{"q": sha(message), "s": {bank_id: score}}``."""
    out: dict[str, dict[str, float]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            out[str(row["q"])] = {str(k): float(v) for k, v in row["s"].items()}
    return out


def reranker_for(path: Path, bank: Sequence[Example], queries: Sequence[Example]) -> StaticReranker:
    """A `StaticReranker` holding every recorded (message, memory) score."""
    recorded = _recorded(path)
    table: dict[str, float] = {}
    for q in queries:
        text = str(q["q"])
        scores = recorded.get(sha(text), {})
        for m in bank:
            if str(m["id"]) in scores:
                table[StaticReranker.key(text, str(m["content"]))] = scores[str(m["id"])]
    return StaticReranker(table)


def missing_messages(path: Path, queries: Sequence[Example]) -> list[str]:
    """Messages with no recorded scores (the file needs `just eval-rerank`)."""
    have = _recorded(path)
    return [str(q["q"]) for q in queries if sha(str(q["q"])) not in have]


def render_scores(rows: Sequence[tuple[str, Mapping[str, float]]]) -> str:
    """Rows of (message, {bank_id: score}), written sorted by message sha."""
    lines = sorted(
        (sha(text), {k: round(v, 8) for k, v in sorted(scores.items())}) for text, scores in rows
    )
    return "".join(json.dumps({"q": q, "s": s}, separators=(",", ":")) + "\n" for q, s in lines)
