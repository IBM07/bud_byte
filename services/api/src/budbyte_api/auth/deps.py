"""Auth dependencies (STUB from ticket 07: ticket 06 replaces this file with the real one)."""

from __future__ import annotations

from fastapi import HTTPException, Request

from budbyte_api.models import User


async def current_user(request: Request) -> User:
    raise HTTPException(status_code=401, detail="not authenticated")
