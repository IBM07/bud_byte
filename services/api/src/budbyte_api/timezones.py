"""IANA time zone names: checking what a browser sends, and a lookup that never fails."""

from __future__ import annotations

from datetime import UTC, tzinfo
from functools import cache
from zoneinfo import ZoneInfo, available_timezones

# The system database also lists names a browser rejects ("localtime", "Factory", "posix/..."),
# and the web app formats times with whatever is saved here.
_REGIONS = (
    "Africa/",
    "America/",
    "Antarctica/",
    "Arctic/",
    "Asia/",
    "Atlantic/",
    "Australia/",
    "Europe/",
    "Etc/",
    "Indian/",
    "Pacific/",
)


@cache
def _known() -> frozenset[str]:
    return frozenset(n for n in available_timezones() if n == "UTC" or n.startswith(_REGIONS))


def is_timezone(name: str) -> bool:
    return name in _known()


def zone_of(name: str) -> tzinfo:
    """The named zone, or UTC when the name is unknown."""
    return ZoneInfo(name) if is_timezone(name) else UTC
