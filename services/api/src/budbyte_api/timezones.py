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


# Places people type that are not IANA city names. Countries only where one zone fits.
_ALIASES = {
    "gmt": "UTC",
    "india": "Asia/Kolkata",
    "mumbai": "Asia/Kolkata",
    "delhi": "Asia/Kolkata",
    "new delhi": "Asia/Kolkata",
    "bangalore": "Asia/Kolkata",
    "bengaluru": "Asia/Kolkata",
    "chennai": "Asia/Kolkata",
    "hyderabad": "Asia/Kolkata",
    "pakistan": "Asia/Karachi",
    "lahore": "Asia/Karachi",
    "islamabad": "Asia/Karachi",
    "uae": "Asia/Dubai",
    "abu dhabi": "Asia/Dubai",
    "sharjah": "Asia/Dubai",
    "saudi arabia": "Asia/Riyadh",
    "jeddah": "Asia/Riyadh",
    "uk": "Europe/London",
    "england": "Europe/London",
    "manchester": "Europe/London",
    "germany": "Europe/Berlin",
    "munich": "Europe/Berlin",
    "france": "Europe/Paris",
    "japan": "Asia/Tokyo",
    "china": "Asia/Shanghai",
    "beijing": "Asia/Shanghai",
    "nyc": "America/New_York",
    "boston": "America/New_York",
    "miami": "America/New_York",
    "washington": "America/New_York",
    "san francisco": "America/Los_Angeles",
    "seattle": "America/Los_Angeles",
    "la": "America/Los_Angeles",
    "dallas": "America/Chicago",
    "houston": "America/Chicago",
}


@cache
def _by_name() -> dict[str, str]:
    """Lower-case full name and city -> zone. For a city in two zones the shortest name wins."""
    table: dict[str, str] = {}
    for name in sorted(_known(), key=lambda n: (len(n), n)):
        plain = name.lower().replace("_", " ")
        table.setdefault(plain, name)
        if not name.startswith("Etc/"):
            table.setdefault(plain.rsplit("/", 1)[-1], name)
    return table


def find_timezone(query: str) -> str | None:
    """The zone for a typed city, country or IANA name, or None. "london" -> Europe/London."""
    plain = " ".join(query.lower().replace("_", " ").split())
    return _ALIASES.get(plain) or _by_name().get(plain)
