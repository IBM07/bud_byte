"""Download your data, delete your account (ADR 0010)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from budbyte_api.account.delete import delete_account, is_phrase
from budbyte_api.account.export import (
    EXPORT_LIMIT,
    EXPORT_SCOPE,
    EXPORT_WINDOW,
    build_export,
    file_name,
)
from budbyte_api.auth import sessions
from budbyte_api.auth.deps import current_user
from budbyte_api.auth.rate import check_rate
from budbyte_api.chat.service import TurnBusy
from budbyte_api.db import session_scope
from budbyte_api.deps import Db
from budbyte_api.models import User

router = APIRouter(tags=["account"])

DELETE_LIMIT = 10  # tries per user per window

CurrentUser = Annotated[User, Depends(current_user)]


class DeleteAccountIn(BaseModel):
    phrase: str = Field(max_length=100)


@router.get(
    "/me/export",
    response_class=Response,
    responses={200: {"content": {"application/zip": {}}, "description": "A zip of all your data."}},
)
async def export_data(request: Request, user: CurrentUser, db: Db) -> Response:
    await check_rate(request, EXPORT_SCOPE, str(user.id), EXPORT_LIMIT, window=EXPORT_WINDOW)
    now = datetime.now(UTC)
    return Response(
        await build_export(db, request.app.state.chat, user, now),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{file_name(now)}"',
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/me/delete",
    status_code=204,
    response_class=Response,
    responses={409: {"description": "A reply is being written; nothing was deleted."}},
)
async def delete_me(body: DeleteAccountIn, request: Request, user: CurrentUser, db: Db) -> Response:
    state = request.app.state
    await check_rate(request, "delete", str(user.id), DELETE_LIMIT)
    if not is_phrase(body.phrase):
        raise HTTPException(status_code=422, detail="the phrase does not match")
    # Reading the session may have touched its row; let go of it, or the delete waits for us.
    await db.commit()
    try:
        await delete_account(
            state.chat, session_scope(state.engine), state.redis, state.keys, user.id
        )
    except TurnBusy:
        return JSONResponse(status_code=409, content={"error": "busy"})
    response = Response(status_code=204)
    sessions.clear_cookie(response, state.settings)
    return response
