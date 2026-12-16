"""Memory strength (decay on read, spec 4.1). A pure function: no cron, nothing stored.

``STRENGTH_SQL`` is its SQL twin for ranking inside queries; an integration test pins the two
together. Both clamp age at zero so a clock skew can never push strength above 1.
"""

from __future__ import annotations

import math
from datetime import datetime

FLOOR = 0.05
BASE_HALF_LIFE_DAYS = 14.0
EXP_FLOOR = -50.0  # keeps exp() from underflowing (Postgres raises on it); far below the floor

# Alias ``m`` is the memories table; ``:now`` is a bound timestamptz.
STRENGTH_SQL = """CASE WHEN m.pinned THEN 1.0::float8 ELSE greatest(0.05::float8, exp(
  greatest(-50.0::float8,
    -0.6931471805599453::float8
    * greatest(0.0::float8, extract(epoch from (CAST(:now AS timestamptz)
        - coalesce(m.last_recalled_at, m.created_at)))::float8 / 86400.0)
    / (14.0::float8 * (1 + m.recall_count) * (0.5::float8 + m.salience::float8)
       * (CASE WHEN m.trust = 'untrusted' THEN 0.5::float8 ELSE 1.0::float8 END))
  ))) END"""


UNTRUSTED_HALF_LIFE_FACTOR = 0.5  # text the user did not write fades twice as fast


def half_life_days(salience: float, recall_count: int, trust: str = "trusted") -> float:
    factor = UNTRUSTED_HALF_LIFE_FACTOR if trust == "untrusted" else 1.0
    return BASE_HALF_LIFE_DAYS * (1 + recall_count) * (0.5 + salience) * factor


def strength(
    salience: float,
    recall_count: int,
    created_at: datetime,
    last_recalled_at: datetime | None,
    pinned: bool,
    now: datetime,
    trust: str = "trusted",
) -> float:
    if pinned:
        return 1.0
    age_days = max(0.0, (now - (last_recalled_at or created_at)).total_seconds() / 86400.0)
    exponent = -math.log(2) * age_days / half_life_days(salience, recall_count, trust)
    return max(FLOOR, math.exp(max(EXP_FLOOR, exponent)))
