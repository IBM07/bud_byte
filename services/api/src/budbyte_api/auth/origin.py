"""CSRF defence: state-changing requests must come from the web app origin.

Cookies are SameSite=Lax; this adds an explicit Origin check. With a session cookie the Origin
must equal ``settings.web_origin``; without one an Origin, if sent, must still match (a missing
Origin is fine: server-to-server). The Next.js proxy (Vercel rewrites) keeps the browser Origin.
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from budbyte_api.auth.sessions import COOKIE_NAME

_UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
_EXEMPT_PREFIXES = ("/tg/webhook/",)
_EXEMPT_PATHS = {"/healthz", "/readyz"}


class OriginCheckMiddleware:
    def __init__(self, app: ASGIApp, *, web_origin: str) -> None:
        self.app = app
        self.web_origin = web_origin.rstrip("/")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in _UNSAFE or self._exempt(scope["path"]):
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        origin = request.headers.get("origin")
        must_match = COOKIE_NAME in request.cookies or origin is not None
        if must_match and origin != self.web_origin:
            response = JSONResponse({"detail": "origin not allowed"}, status_code=403)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)

    @staticmethod
    def _exempt(path: str) -> bool:
        return path in _EXEMPT_PATHS or path.startswith(_EXEMPT_PREFIXES)
