"""Tunables for recall and dedupe (spec 4.2). Change them here, not at call sites."""

from __future__ import annotations

VECTOR_CANDIDATES = 50
TEXT_CANDIDATES = 50
RRF_K = 60
MIN_COS = 0.55  # below this a vector-only hit is noise
TURN_K = 5  # memories injected into one chat turn
RECALL_K = 8  # memories returned for an explicit recall
FORGET_K = 3
FORGET_MIN_COS = 0.6
DEDUPE_COS = 0.90  # a new fact this close to an active one reinforces it instead
