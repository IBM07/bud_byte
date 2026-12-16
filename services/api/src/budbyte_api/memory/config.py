"""Tunables for recall and dedupe (spec 4.2). Change them here, not at call sites."""

from __future__ import annotations

VECTOR_CANDIDATES = 50
TEXT_CANDIDATES = 50
RRF_K = 60
MIN_COS = 0.55  # below this a vector-only hit is noise
# Ambient recall (ADR 0008): an ordinary chat turn fetches AMBIENT_CANDIDATES by hybrid search,
# the cross-encoder scores each against the message, and at most AMBIENT_K with a score of
# AMBIENT_MIN_SCORE or more reach the buddy. Calibrated on evals/sets/ambient.jsonl (see the
# ambient eval for the numbers); bge-reranker-base gives unrelated pairs ~0.0001-0.001.
AMBIENT_CANDIDATES = 8
AMBIENT_K = 3
AMBIENT_MIN_SCORE = 0.05
RECALL_K = 8  # memories returned for an explicit recall
FORGET_K = 3
FORGET_MIN_COS = 0.6
DEDUPE_COS = 0.90  # a new fact this close to an active one reinforces it instead
