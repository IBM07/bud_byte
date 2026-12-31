"""Client IP for rate limits and session metadata."""

from __future__ import annotations

from starlette.requests import HTTPConnection

from budbyte_api.settings import Settings


def client_ip(request: HTTPConnection, settings: Settings) -> str:
    """``request.client.host``, or the first ``X-Forwarded-For`` hop when prod-like.

    On Render the proxy sets X-Forwarded-For and ``client.host`` is the proxy. The first hop is
    trusted only in staging/production; locally the header is ignored so it cannot be spoofed to
    dodge limits. A client-supplied XFF can still lead the list behind an appending proxy, so
    this is for coarse abuse limits and session metadata, never authorisation.
    """
    if settings.is_prod_like:
        forwarded = request.headers.get("x-forwarded-for", "")
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown"
