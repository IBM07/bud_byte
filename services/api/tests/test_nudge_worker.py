"""The worker's side of nudges: failed sends come back, and quick presses add up."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import fakeredis
import httpx
import pytest

from budbyte_api import worker
from budbyte_api.models import Commitment
from budbyte_api.redis_keys import RedisKeys
from budbyte_api.settings import Settings
from budbyte_api.telegram import todo_buttons
from budbyte_api.telegram.client import TelegramClient, TelegramError, TelegramRefusedError
from budbyte_api.telegram.commands import CommandContext, handle_callback


@asynccontextmanager
async def _scope() -> AsyncGenerator[Any]:
    yield object()


class FakeTg:
    def __init__(self) -> None:
        self.edits: list[tuple[str, Any]] = []

    async def answer_callback_query(self, _id: str) -> None: ...

    async def edit_message_text(
        self, _chat: int, _message: int, text: str, *, buttons: Any = None
    ) -> None:
        self.edits.append((text, buttons))


@pytest.fixture
def ctx(settings: Settings, fake_redis: fakeredis.FakeAsyncRedis, keys: RedisKeys) -> Any:
    return CommandContext(
        tg=cast(Any, FakeTg()),
        redis=fake_redis,
        keys=keys,
        settings=settings,
        session_scope=cast(Any, _scope),
    )


async def test_only_the_last_failed_attempt_goes_back_on_the_index(
    ctx: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def down(*_a: Any) -> None:
        raise TelegramError("502")

    monkeypatch.setattr(worker, "fire_nudge", down)
    due = int(datetime.now(UTC).timestamp())
    job: Any = {
        "type": "nudge.fire",
        "user_id": str(uuid4()),
        "commitment_id": str(uuid4()),
        "due": due,
    }
    for attempts, waiting in ((0, 0), (worker.MAX_ATTEMPTS - 1, 1)):
        with pytest.raises(TelegramError):
            await worker.handle_job({**job, "_attempts": attempts}, ctx=ctx, chat=None)
        assert await ctx.redis.zcard(ctx.keys.nudge_due()) == waiting


async def test_two_quick_presses_both_stay_on_the_message(
    ctx: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    a, b = Commitment(id=uuid4(), title="Rent"), Commitment(id=uuid4(), title="Sam")
    names = {str(a.id): "Rent", str(b.id): "Sam"}

    async def answer(_scope: Any, _service: Any, job: Any) -> str:
        return f"Done: {names[job['data'].rpartition(':')[2]]}"

    monkeypatch.setattr(todo_buttons, "answer_press", answer)
    now = datetime.now(UTC)
    buttons = [
        [list(b) for b in r] for r in todo_buttons.checkin_buttons([a, b], None, now=now, tz="UTC")
    ]
    # Both taps carry the message as it was before either edit.
    base = {"chat_id": 1, "message_id": 9, "message_text": "Today", "message_buttons": buttons}
    for row in (a, b):
        await handle_callback(ctx, {**base, "data": f"todo:d:{row.id}"})
    assert ctx.tg.edits == [
        ("Today\n\nDone: Rent", [[("✅ Sam", f"todo:d:{b.id}")]]),
        ("Today\n\nDone: Rent\n\nDone: Sam", None),
    ]


@pytest.mark.parametrize(
    ("code", "refused"), [(403, True), (400, True), (429, False), (502, False)]
)
async def test_only_permanent_errors_count_as_refused(code: int, refused: bool) -> None:
    def reply(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(code, json={"ok": False, "error_code": code, "description": "x"})

    client = TelegramClient("t")
    await client.aclose()
    client._http = httpx.AsyncClient(  # pyright: ignore[reportPrivateUsage]
        transport=httpx.MockTransport(reply), base_url="http://tg"
    )
    async with client:
        with pytest.raises(TelegramError) as err:
            await client.send_message(1, "hi")
    assert isinstance(err.value, TelegramRefusedError) is refused


async def test_pc_jobs_reach_the_pc_code(ctx: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    told: list[Any] = []
    closed: list[Any] = []

    async def tell(_ctx: Any, job: Any) -> None:
        told.append(job["text"])

    async def overdue(_self: Any, user_id: UUID) -> list[Any]:
        closed.append(user_id)
        return []

    monkeypatch.setattr(worker, "tell", tell)
    monkeypatch.setattr(worker.DesktopService, "overdue", overdue)
    me = uuid4()
    job: Any = {"type": "desktop.tell", "user_id": str(me), "action_id": str(uuid4()), "text": "Hi"}
    await worker.handle_job(job, ctx=ctx, chat=None)
    await worker.handle_job({**job, "action_id": "broken"}, ctx=ctx, chat=None)
    await worker.handle_job({"type": "desktop.overdue", "user_id": str(me)}, ctx=ctx, chat=None)
    assert (told, closed) == (["Hi"], [me])
