"""Eval sets are synthetic: none may look like a leaked credential (secret scanners flag them)."""

from __future__ import annotations

import re

from evals.harness import EVALS_DIR

SECRET_SHAPE = re.compile(r"(?i)\b(password|passcode|pin|code|token|key)\b\s*(is|:|=)\s*\S*\d")


def test_no_set_contains_a_credential_shaped_value() -> None:
    hits: list[str] = []
    for path in sorted((EVALS_DIR / "sets").glob("*.jsonl")):
        if path.name == "recall_vectors.jsonl":
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if SECRET_SHAPE.search(line):
                hits.append(f"{path.name}:{n}: {SECRET_SHAPE.search(line).group(0)!r}")  # type: ignore[union-attr]
    assert not hits, hits
