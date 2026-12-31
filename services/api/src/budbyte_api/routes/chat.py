"""Chat API: stream a turn over SSE, read the conversation history."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Sequence
from typing import Annotated, Any, Literal
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession

from budbyte_api import repo
from budbyte_api.auth.deps import current_user
from budbyte_api.chat.service import ChatService, TurnBusy
from budbyte_api.commitments import store
from budbyte_api.deps import Db
from budbyte_api.graphs import TurnDelta
from budbyte_api.graphs.app_reply import ABOUT_YOUR_DATA
from budbyte_api.graphs.commitments import todo_action
from budbyte_api.graphs.state import TodoAction, Turn
from budbyte_api.llm.quota import RedisQuotaGuard
from budbyte_api.llm.types import AllProvidersFailed, QuotaExhausted, Tier
from budbyte_api.memory.service import MemoryService
from budbyte_api.models import User

router = APIRouter(tags=["chat"])
log = structlog.get_logger()

CurrentUser = Annotated[User, Depends(current_user)]

ErrorCode = Literal["busy", "quota", "providers_down", "internal"]
ERROR_MESSAGES: dict[ErrorCode, str] = {
    "busy": "Still thinking about your last message. Try again in a moment.",
    "quota": "I'm out of free thinking budget for now. Try again later.",
    "providers_down": "My language models are unreachable right now. Try again soon.",
    "internal": "Something went wrong on my side.",
}


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class ForgetActionOut(BaseModel):
    """A button that forgets one memory; the client confirms it."""

    type: Literal["forget"]
    memory_id: str
    label: str
    done: bool = False  # the memory is gone already


class TodoActionOut(BaseModel):
    """A to-do this message added: the client shows an editable chip with Undo."""

    type: Literal["todo"]
    commitment_id: str
    label: str
    due_at: str | None
    due_kind: Literal["none", "date", "datetime"]


class OpenActionOut(BaseModel):
    """A button that opens a page of the website. The client knows where each page is."""

    type: Literal["open"]
    page: Literal["settings_data"]


ActionOut = Annotated[ForgetActionOut | TodoActionOut | OpenActionOut, Field(discriminator="type")]
_ACTIONS: TypeAdapter[list[ActionOut]] = TypeAdapter(list[ActionOut])


class TurnOut(BaseModel):
    id: str
    role: Literal["user", "buddy"]
    text: str
    at: str
    channel: str
    actions: list[ActionOut] = []


class HistoryOut(BaseModel):
    messages: list[TurnOut]
    tier: Tier


class TokenEvent(BaseModel):
    """SSE ``event: token`` data."""

    text: str


class DoneEvent(BaseModel):
    """SSE ``event: done`` data."""

    message_id: str
    tier: Tier
    chips: list[str]
    actions: list[ActionOut] = []


class ErrorEvent(BaseModel):
    """SSE ``event: error`` data."""

    code: ErrorCode
    message: str


def _page_links(text: str) -> list[dict[str, str]]:
    """The page a reply of ours points to. Read from its text, not kept with the turn: older
    answers get the button too, and a rollback never meets an action it doesn't know."""
    return [{"type": "open", "page": "settings_data"}] if text in ABOUT_YOUR_DATA else []


def _sse(event: str, data: BaseModel) -> str:
    return f"event: {event}\ndata: {data.model_dump_json()}\n\n"


def _error(code: ErrorCode) -> str:
    return _sse("error", ErrorEvent(code=code, message=ERROR_MESSAGES[code]))


# Turns that outlive their HTTP response (client closed the tab / lost signal). Holding a
# reference keeps them from being garbage-collected before the reply is checkpointed.
_DETACHED: set[asyncio.Task[None]] = set()
_END = object()


async def _produce(
    chat: ChatService, user_id: str, text: str, timezone: str, out: asyncio.Queue[object]
) -> None:
    """Run the whole turn regardless of the client, pushing SSE frames into ``out``."""
    try:
        async for event in chat.turn(user_id, "web", text, timezone=timezone):
            if isinstance(event, TurnDelta):
                out.put_nowait(_sse("token", TokenEvent(text=event.text)))
            else:
                out.put_nowait(
                    _sse(
                        "done",
                        DoneEvent(
                            message_id=event.message_id,
                            tier=event.tier,
                            chips=[],
                            actions=_ACTIONS.validate_python(
                                [*event.actions, *_page_links(event.text)]
                            ),
                        ),
                    )
                )
    except TurnBusy:
        out.put_nowait(_error("busy"))
    except QuotaExhausted:
        out.put_nowait(_error("quota"))
    except AllProvidersFailed:
        out.put_nowait(_error("providers_down"))
    except Exception as exc:
        # Never leak exception text to the client.
        log.error("chat.turn_failed", error=type(exc).__name__)
        out.put_nowait(_error("internal"))
    finally:
        out.put_nowait(_END)


async def _stream(chat: ChatService, user_id: str, text: str, timezone: str) -> AsyncGenerator[str]:
    """Relay frames to the client. If the client disconnects, the turn keeps running to the
    end so the buddy's reply is still saved (it shows up in history and on Telegram)."""
    out: asyncio.Queue[object] = asyncio.Queue()
    task = asyncio.create_task(_produce(chat, user_id, text, timezone, out))
    _DETACHED.add(task)
    task.add_done_callback(_DETACHED.discard)
    yield ": ok\n\n"  # flushes headers through buffering proxies at once
    while True:
        frame = await out.get()
        if frame is _END:
            return
        yield str(frame)


@router.post(
    "/chat/messages",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Server-sent events: `token`* then `done`, or `error`.",
            "content": {
                "text/event-stream": {
                    "schema": {"type": "string"},
                    "examples": {
                        "turn": {
                            "value": 'event: token\ndata: {"text":"Hi"}\n\n'
                            'event: done\ndata: {"message_id":"…","tier":"full",'
                            '"chips":[],"actions":[]}\n\n'
                        }
                    },
                }
            },
        }
    },
)
async def post_message(body: ChatIn, request: Request, user: CurrentUser) -> StreamingResponse:
    chat: ChatService = request.app.state.chat
    return StreamingResponse(
        _stream(chat, str(user.id), body.text, user.timezone),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _added_todos(
    db: AsyncSession, user: User, turns: Sequence[Turn]
) -> dict[str, list[TodoAction]]:
    """Buddy turn id -> the to-dos the message before it added. Read from the to-dos, not kept
    with the turn: background capture adds them after the reply, and undone ones must go."""
    asked = [t["id"] for t in turns if t["role"] == "user"]
    found: dict[str, list[TodoAction]] = {}
    for row in await store.from_messages(db, user.id, asked):
        found.setdefault(str(row.source_message_id), []).append(todo_action(row))
    shown: dict[str, list[TodoAction]] = {}
    waiting: list[TodoAction] = []
    for turn in turns:
        if turn["role"] == "user":
            waiting = found.get(turn["id"], [])
        elif waiting:
            shown[turn["id"]], waiting = waiting, []
    return shown


async def _kept_actions(
    memory: MemoryService | None, user: User, turns: Sequence[Turn]
) -> dict[str, list[dict[str, Any]]]:
    """Buddy turn id -> its saved buttons, each Forget button knowing whether it was used.
    One for a memory that a correction replaced since then is left out."""
    actions: dict[str, list[dict[str, Any]]] = {
        t["id"]: [dict(a) for a in t.get("actions", [])] for t in turns
    }
    forget = [a for found in actions.values() for a in found if a["type"] == "forget"]
    if memory is not None and forget:
        ids = [UUID(str(a["memory_id"])) for a in forget]
        active = {str(m.id) for m in await memory.find(user.id, ids)}
        replaced = {str(i) for i in await memory.existing(user.id, ids)} - active
        for a in forget:
            a["done"] = a["memory_id"] not in active
        return {
            turn_id: [a for a in found if a.get("memory_id") not in replaced]
            for turn_id, found in actions.items()
        }
    return actions


@router.get("/chat/messages", response_model=HistoryOut)
async def get_messages(
    request: Request,
    user: CurrentUser,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> HistoryOut:
    chat: ChatService = request.app.state.chat
    turns = await chat.history(str(user.id), limit)
    added = await _added_todos(db, user, turns)
    kept = await _kept_actions(getattr(request.app.state, "memory", None), user, turns)
    tier: Tier = "full"
    guard: Any = getattr(request.app.state.gateway, "quota", None)
    if isinstance(guard, RedisQuotaGuard):
        byok = bool(await repo.list_provider_keys(db, user.id))
        tier = (await guard.today(str(user.id), byok)).tier
    return HistoryOut(
        messages=[
            TurnOut(
                id=t["id"],
                role=t["role"],
                text=t["text"],
                at=t["at"],
                channel=t["channel"],
                actions=_ACTIONS.validate_python(
                    [
                        *kept[t["id"]],
                        *added.get(t["id"], []),
                        *(_page_links(t["text"]) if t["role"] == "buddy" else []),
                    ]
                ),
            )
            for t in turns
        ],
        tier=tier,
    )
