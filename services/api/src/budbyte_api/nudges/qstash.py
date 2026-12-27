"""Checks that a request really came from our QStash schedule.

QStash signs each request with a short-lived HS256 JWT in ``Upstash-Signature``
(https://upstash.com/docs/qstash/howto/signature). Two keys are valid at once so they can be
rotated. Only HS256 is accepted, whatever the token's own header claims."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
from collections.abc import Sequence
from typing import Any, cast
from urllib.parse import urlsplit

ISSUER = "Upstash"
LEEWAY_SECONDS = 30
MAX_TOKEN_CHARS = 4096


def _decode(part: str) -> bytes:
    return base64.b64decode(part + "=" * (-len(part) % 4), altchars=b"-_", validate=True)


def _json(part: str) -> dict[str, Any]:
    value: object = json.loads(_decode(part))
    if not isinstance(value, dict):
        raise ValueError("not an object")
    return cast(dict[str, Any], value)


def _signed(signing_input: str, signature: bytes, keys: Sequence[str]) -> bool:
    ok = False
    for key in keys:
        expected = hmac.new(key.encode(), signing_input.encode(), hashlib.sha256).digest()
        ok |= hmac.compare_digest(expected, signature)
    return ok


def verify(
    token: str, body: bytes, *, keys: Sequence[str], host: str, path: str, now: float
) -> bool:
    """True only for an unexpired token, signed with one of ``keys``, for exactly this body
    and this https address."""
    if not token or len(token) > MAX_TOKEN_CHARS or not token.isascii() or not all(keys):
        return False
    try:
        head, payload, sig = token.split(".")
        if not _signed(f"{head}.{payload}", _decode(sig), keys):
            return False
        if _json(head).get("alg") != "HS256":
            return False
        claims = _json(payload)
        url = urlsplit(str(claims["sub"]))
        body_hash = _decode(str(claims["body"]))
        starts, ends = float(claims["nbf"]), float(claims["exp"])
    except (ValueError, KeyError, TypeError, binascii.Error):
        return False
    return (
        claims.get("iss") == ISSUER
        and (url.scheme, url.netloc.lower(), url.path) == ("https", host.lower(), path)
        and starts - LEEWAY_SECONDS <= now < ends + LEEWAY_SECONDS
        and hmac.compare_digest(body_hash, hashlib.sha256(body).digest())
    )
