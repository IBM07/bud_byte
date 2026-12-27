"""Machine-to-machine endpoints. Not in the public API schema."""

from __future__ import annotations

import time

import structlog
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel

from budbyte_api.nudges import index
from budbyte_api.nudges.qstash import verify
from budbyte_api.settings import Settings, secret

router = APIRouter(tags=["internal"], include_in_schema=False)
log = structlog.get_logger()

MAX_BODY_BYTES = 4096


class TickOut(BaseModel):
    queued: int


async def _small_body(request: Request) -> bytes:
    """The raw body, giving up as soon as it is too big."""
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY_BYTES:
            raise HTTPException(status_code=413)
    return body


@router.post("/internal/tick", response_model=TickOut)
async def tick(request: Request, upstash_signature: str = Header(default="")) -> TickOut:
    """Called by QStash every 10 minutes: keeps the free host awake and queues what is due.
    Never touches Postgres, so it does not keep the database awake too."""
    settings: Settings = request.app.state.settings
    configured = (settings.qstash_current_signing_key, settings.qstash_next_signing_key)
    keys = [key for value in configured if (key := secret(value))]
    if not keys:
        raise HTTPException(status_code=503, detail="tick is not configured")
    body = await _small_body(request)
    host = request.headers.get("host", "")
    if not verify(
        upstash_signature, body, keys=keys, host=host, path=request.url.path, now=time.time()
    ):
        log.warning("internal.tick_rejected")
        raise HTTPException(status_code=401)
    state = request.app.state
    return TickOut(queued=await index.dispatch_due(state.redis, state.keys, now=time.time()))
