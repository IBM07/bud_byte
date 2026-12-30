"""A shutdown in the middle of a Telegram message: the job runs again, the message counts once."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any, cast

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from budbyte_api.graphs import Graph, TurnDone, build_graph, history, run_turn
from budbyte_api.graphs.commitment_parser import ParsedItem
from budbyte_api.graphs.state import Turn
from budbyte_api.graphs.supervisor import append_turn
from budbyte_api.llm.types import LLMRequest, LLMResult, StreamEvent
from tests.test_commitments_node import NOW, USER, FakeTodos, Gw, todo
from tests.test_graph import CANARY, FakeGateway, make_graph


class Hanging(FakeGateway):
    """Waits forever at one step, until told to go on."""

    def __init__(self, at: str) -> None:
        super().__init__()
        self.at: str | None = at
        self.reached = asyncio.Event()

    async def _wait(self, task: str) -> None:
        if self.at == task:
            self.reached.set()
            await asyncio.Event().wait()

    async def complete(self, req: LLMRequest) -> LLMResult:
        await self._wait(req.task)
        return await super().complete(req)

    def stream(self, req: LLMRequest) -> AsyncIterator[StreamEvent]:
        inner = super().stream(req)

        async def gen() -> AsyncIterator[StreamEvent]:
            await self._wait(req.task)
            async for event in inner:
                yield event

        return gen()


async def say(graph: Graph, text: str, message_id: str | None = "tg-1") -> TurnDone:
    events = [
        e
        async for e in run_turn(
            graph,
            user_id=USER,
            channel="telegram",
            text=text,
            message_id=message_id,
            resume=message_id is not None,
        )
    ]
    assert isinstance(events[-1], TurnDone)
    return events[-1]


async def _killed(graph: Graph, gw: Any, text: str) -> None:
    task = asyncio.create_task(say(graph, text))
    await asyncio.wait_for(gw.reached.wait(), 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    gw.at = None  # the new worker's calls get through


async def _texts(graph: Graph) -> list[str]:
    return [t["text"] for t in await history(graph, USER)]


@pytest.mark.parametrize("step", ["route", "agent"])
async def test_a_message_cut_off_by_a_shutdown_is_recorded_once(step: str) -> None:
    gw = Hanging(step)
    graph = make_graph(gw, InMemorySaver())
    await _killed(graph, gw, "hello")
    done = await say(graph, "hello")
    assert done.text == "ok"
    assert done.user_at
    assert await _texts(graph) == ["hello", "ok"]
    assert len(gw.by_task("route")) == 1  # what was finished is not done again


async def test_a_finished_message_is_answered_again_without_running_again() -> None:
    gw = FakeGateway()
    graph = make_graph(gw, InMemorySaver())
    first = await say(graph, "hello")
    calls = len(gw.requests)
    assert await say(graph, "hello") == first
    assert len(gw.requests) == calls
    assert await _texts(graph) == ["hello", "ok"]


async def test_also_when_something_was_said_on_the_web_meanwhile() -> None:
    gw = FakeGateway()
    graph = make_graph(gw, InMemorySaver())
    first = await say(graph, "forget my gym code")
    await say(graph, "from the web", None)
    again = await say(graph, "forget my gym code")
    assert (again.message_id, again.text) == (first.message_id, first.text)
    # What that turn did is not known any more: nothing may be read out of the message twice.
    assert again.memory_saved
    assert again.todos_handled
    assert len(await _texts(graph)) == 4


async def test_a_nudge_that_came_in_between_is_not_the_answer() -> None:
    gw = Hanging("agent")
    graph = make_graph(gw, InMemorySaver())
    await _killed(graph, gw, "hello")
    nudge = Turn(
        id="nudge-1", role="buddy", text="Call Sam", at=NOW.isoformat(), channel="telegram"
    )
    await append_turn(graph, USER, nudge)
    assert (await say(graph, "hello")).text == "ok"
    ids = [t["id"] for t in await history(graph, USER)]
    assert len(ids) == len(set(ids))


async def test_a_second_shutdown_after_a_nudge_does_not_ask_a_third_time() -> None:
    gw = Hanging("agent")
    graph = make_graph(gw, InMemorySaver())
    await _killed(graph, gw, "hello")
    nudge = Turn(
        id="nudge-1", role="buddy", text="Call Sam", at=NOW.isoformat(), channel="telegram"
    )
    await append_turn(graph, USER, nudge)
    first = await say(graph, "hello")
    seen = await _texts(graph)
    assert await say(graph, "hello") == first  # answered, but the job was never ticked off
    assert await _texts(graph) == seen


async def test_a_to_do_ticked_off_before_the_shutdown_is_not_ticked_off_again() -> None:
    class HangingTodos(Hanging, Gw):
        def __init__(self, *items: ParsedItem) -> None:
            Gw.__init__(self, *items)
            self.at, self.reached = "agent", asyncio.Event()

    todos = FakeTodos(todo("Standup"))
    gw = HangingTodos(ParsedItem(op="complete", target=1))
    graph = build_graph(
        gw, InMemorySaver(), canary=CANARY, clock=lambda: NOW, todos=cast(Any, todos)
    )
    task = asyncio.create_task(say(graph, "standup is done"))
    await asyncio.wait(
        {task, asyncio.create_task(gw.reached.wait())}, return_when="FIRST_COMPLETED"
    )
    task.cancel()
    await asyncio.wait({task})
    gw.at = None
    done = await say(graph, "standup is done")
    assert [op for op, _ in todos.log] == ["complete"]  # a repeating one would skip a day
    assert done.todos_handled
