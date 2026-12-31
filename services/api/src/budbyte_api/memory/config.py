"""Tunables for recall and dedupe (spec 4.2). Change them here, not at call sites."""

from __future__ import annotations

VECTOR_CANDIDATES = 50
TEXT_CANDIDATES = 50
RRF_K = 60
MIN_COS = 0.55  # below this a vector-only hit is noise
# Ambient recall (ADR 0008): an ordinary chat turn fetches AMBIENT_CANDIDATES by hybrid search,
# the cross-encoder scores each against the message, and at most AMBIENT_K with a score of
# AMBIENT_MIN_SCORE or more reach the buddy. bge-reranker-base gives unrelated pairs ~0.0001-0.001.
# Calibrated 2026-12-16 on evals/sets/ambient.jsonl (60 messages, 144 memories), reranking each
# message's 8 nearest memories with no cosine floor (stricter than search): 0.01 surfaces one on 5%
# of small-talk/unrelated messages and finds 90% of related ones; 0.02 gives 5%/85%, 0.05 2.5%/70%.
AMBIENT_CANDIDATES = 8
AMBIENT_K = 3
AMBIENT_MIN_SCORE = 0.01
RECALL_K = 8  # memories returned for an explicit recall
# "remember X" this close to a stored memory, with no new detail in it, is known already. Measured
# 2026-12-31 on 11 pairs: the same fact scored 0.80 to 0.92, a different one 0.66 to 0.74.
KNOWN_COS = 0.78
FORGET_K = 3
FORGET_MIN_COS = 0.6
DEDUPE_COS = 0.90  # a new fact this close to an active one reinforces it instead
MAX_MARKDOWN = 4000  # how long the profile can be; the buddy reads all of it
