"""Memory node: runs between the supervisor and the companion, every turn.

It loads the profile, then does the one thing the route calls for (save, recall, forget
candidates, "where was I?", or ambient recall) and hands the companion a ``MemoryContext``.
Chat must never break because of memory: any failure degrades to an empty ambient context.
Never log message or memory text: counts and ids only.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID

import structlog
from langchain_core.runnables import RunnableConfig

from budbyte_api.commitments.capture import FoundTodo, capture
from budbyte_api.graphs.commitments import added_context, load_prefs
from budbyte_api.graphs.state import (
    AgentState,
    ForgetAction,
    MemoryContext,
    RecalledItem,
    Route,
    Turn,
)
from budbyte_api.memory.config import FORGET_K, FORGET_MIN_COS, RECALL_K
from budbyte_api.memory.types import Channel, OnTodos, Recalled, Trust
from budbyte_api.models import Commitment
from budbyte_api.queue import Lane
from budbyte_api.timezones import zone_of

if TYPE_CHECKING:  # type-only: a runtime import closes the graphs <-> memory cycle
    from budbyte_api.commitments.service import CommitmentService
    from budbyte_api.memory.service import MemoryService

log = structlog.get_logger()

MIN_CONFIDENCE = 0.6  # below this the companion asks a clarifying question instead
PROFILE_CHARS = 2000
LABEL_CHARS = 60


def _last_user_turn(state: AgentState) -> Turn | None:
    return next((t for t in reversed(state.get("messages", [])) if t["role"] == "user"), None)


def action_label(content: str) -> str:
    flat = " ".join(content.split())
    return flat if len(flat) <= LABEL_CHARS else flat[: LABEL_CHARS - 1].rstrip() + "…"


def _item(hit: Recalled, zone: Any) -> RecalledItem:
    day = hit.created_at.astimezone(zone)
    return {
        "id": str(hit.id),
        "kind": hit.kind,
        "content": hit.content,
        "trust": hit.trust,
        "when": f"{day.day} {day:%b}",
    }


def _intent(route: Route | None) -> str:
    if route is None or route.confidence < MIN_CONFIDENCE:
        return "chat"
    return route.intent


def make_memory_node(
    memory: MemoryService | None,
    todos: CommitmentService | None = None,
    *,
    clock: Callable[[], datetime],
) -> Any:
    async def run(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
        failure = state.get("failure")
        turn = _last_user_turn(state)
        configurable = config.get("configurable") or {}
        raw_uid = configurable.get("user_id")
        if failure is not None or memory is None or turn is None or raw_uid is None:
            return {"memory": None}
        added: list[Commitment] = []
        user_id = UUID(str(raw_uid))
        tz = str(configurable.get("timezone") or "UTC")

        async def on_todos(found: Sequence[FoundTodo]) -> None:
            if todos is None:
                return
            added.extend(
                await capture(
                    todos,
                    user_id,
                    found,
                    text=turn["text"],
                    channel=turn["channel"],
                    message_id=turn["id"],
                    at=clock(),
                    tz=tz,
                )
            )

        try:
            ctx = await _build(memory, state, turn, user_id, configurable, clock, on_todos)
        except Exception as exc:  # chat must never break because of memory
            log.warning("memory.node_failed", error=type(exc).__name__)
            ctx = MemoryContext(mode="unavailable", profile="", recalled=[])
        if not added:
            return {"memory": ctx}
        hint, prefs = False, None
        if todos is not None and any(row.due_kind == "datetime" for row in added):
            try:
                hint = await todos.zone_unconfirmed(user_id)
            except Exception as exc:  # the to-dos are saved: still say so
                log.warning("memory.zone_check_failed", error=type(exc).__name__)
            prefs = await load_prefs(todos, user_id)
        todo = added_context(added, clock(), tz, zone_hint=hint, prefs=prefs)
        return {"memory": ctx, "todo": todo}

    return run


async def _build(
    memory: MemoryService,
    state: AgentState,
    turn: Turn,
    user_id: UUID,
    configurable: dict[str, Any],
    clock: Callable[[], datetime],
    on_todos: OnTodos,
) -> MemoryContext:
    zone = zone_of(configurable.get("timezone") or "UTC")
    text = turn["text"]
    intent = _intent(state.get("route"))
    profile = (await memory.profiles.get(user_id)).markdown[:PROFILE_CHARS]
    ctx: MemoryContext = {"mode": "ambient", "profile": profile, "recalled": []}

    if intent == "memory_save":
        # Fail closed (same as jobs.py): only the exact value "trusted" is trusted.
        trust: Trust = "trusted" if configurable.get("trust") == "trusted" else "untrusted"
        # extract_and_store (not save_from_message): the reply quotes what was saved.
        saved = await memory.extract_and_store(
            user_id,
            text,
            channel=cast(Channel, turn["channel"]),
            message_id=turn["id"],
            trust=trust,
            lane=Lane.INTERACTIVE,
            timezone=str(configurable.get("timezone") or "UTC"),
            on_todos=on_todos,
        )
        # "skipped" stored nothing (an untrusted save that would touch a trusted row).
        stored = [s for s in saved if s.outcome.action != "skipped"]
        ctx["mode"] = "saved" if stored else "save_empty"
        ctx["saved"] = [s.item.content for s in stored]
    elif intent == "memory_recall":
        hits = await memory.recall(user_id, text, k=RECALL_K)
        ctx["mode"] = "recall"
        ctx["recalled"] = [_item(h, zone) for h in hits]
    elif intent == "memory_forget":
        hits = await memory.recall(user_id, text, k=FORGET_K, min_cos=FORGET_MIN_COS, touch=False)
        ctx["mode"] = "forget"
        ctx["recalled"] = [_item(h, zone) for h in hits]
        ctx["actions"] = [
            ForgetAction(type="forget", memory_id=str(h.id), label=action_label(h.content))
            for h in hits
        ]
    elif intent == "context_restore":
        ctx["mode"] = "restore"
        ctx["episode"] = await memory.episodes.where_was_i(user_id, clock())
    else:
        # Ambient: only memories the reranker judges to be about this message (ADR 0008).
        hits = await memory.ambient(user_id, text)
        ctx["recalled"] = [_item(h, zone) for h in hits]
    return ctx
