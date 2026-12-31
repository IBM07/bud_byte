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
from budbyte_api.graphs.forget_reply import (
    ASK,
    answers_ask,
    ends_pointing,
    in_profile,
    points_back,
)
from budbyte_api.graphs.save_reply import already_known
from budbyte_api.graphs.state import (
    AgentState,
    ForgetAction,
    MemoryContext,
    RecalledItem,
    Route,
    Turn,
    TurnAction,
    readable,
)
from budbyte_api.memory.config import FORGET_K, FORGET_MIN_COS, MAX_MARKDOWN, RECALL_K
from budbyte_api.memory.types import Channel, OnTodos, Recalled, Trust
from budbyte_api.models import Commitment
from budbyte_api.queue import Lane
from budbyte_api.timezones import zone_of

if TYPE_CHECKING:  # type-only: a runtime import closes the graphs <-> memory cycle
    from budbyte_api.commitments.service import CommitmentService
    from budbyte_api.memory.service import MemoryService

log = structlog.get_logger()

MIN_CONFIDENCE = 0.6  # below this the companion asks a clarifying question instead
LABEL_CHARS = 60
OFFER_TURNS = 3  # how many buddy turns after a forget request still count as being about it
EXCHANGE_CHARS = 500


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
    profile = (await memory.profiles.get(user_id)).markdown[:MAX_MARKDOWN]
    ctx: MemoryContext = {"mode": "ambient", "profile": profile, "recalled": []}
    turns = readable(state.get("messages", []), state.get("forgotten_at"))
    earlier = turns[:-1]  # without the message being answered
    offer = await _open_offer(memory, user_id, earlier)
    if offer is not None:
        ctx["offer"] = offer

    # An answer to "What should I forget?", not a new question or something to save.
    if intent in ("chat", "memory_recall") and _asked_which(earlier) and answers_ask(text):
        hits = await _forgettable(memory, user_id, text)
        if hits:
            return _forget(ctx, hits)

    if intent == "memory_save":
        # Fail closed (same as jobs.py): only the exact value "trusted" is trusted.
        trust: Trust = "trusted" if configurable.get("trust") == "trusted" else "untrusted"
        source = state.get("save_from")  # "yes, save it": the message to save is an earlier one
        if source is None:
            source = turn
        elif not source.get("trusted"):
            trust = "untrusted"  # saying yes to someone else's words doesn't make them the user's
        earlier_one = source is not turn
        # extract_and_store (not save_from_message): the reply quotes what was saved.
        saved = await memory.extract_and_store(
            user_id,
            source["text"],
            channel=cast(Channel, source["channel"]),
            message_id=source["id"],
            trust=trust,
            lane=Lane.INTERACTIVE,
            timezone=str(configurable.get("timezone") or "UTC"),
            at=datetime.fromisoformat(source["at"]) if earlier_one else None,
            # An earlier message's to-dos were read when it was sent.
            on_todos=None if earlier_one else on_todos,
        )
        # "skipped" stored nothing (an untrusted save that would touch a trusted row).
        stored = [s for s in saved if s.outcome.action != "skipped"]
        ctx["mode"] = "saved" if stored else "save_empty"
        ctx["saved"] = [s.item.content for s in stored]
        if not saved:  # nothing new in it: usually because it is stored already
            hits = await memory.recall(user_id, source["text"], k=RECALL_K, touch=False)
            if known := already_known(source["text"], hits):
                ctx["mode"], ctx["known"] = "known", known
    elif intent == "memory_recall":
        hits = await memory.recall(user_id, text, k=RECALL_K)
        ctx["mode"] = "recall"
        ctx["recalled"] = [_item(h, zone) for h in hits]
    elif intent == "memory_forget":
        if not points_back(text):
            hits = await _forgettable(memory, user_id, text)
            if hits or not ends_pointing(text):
                return _forget(ctx, hits)
        if offer:  # "both", "give me the buttons": the same ones again
            ctx["mode"], ctx["actions"] = "forget", offer
            return ctx
        return _forget(ctx, await _just_mentioned(memory, user_id, earlier))
    elif intent == "context_restore":
        ctx["mode"] = "restore"
        ctx["episode"] = await memory.episodes.where_was_i(user_id, clock())
    else:
        # Ambient: only memories the reranker judges to be about this message (ADR 0008).
        hits = await memory.ambient(user_id, text)
        ctx["recalled"] = [_item(h, zone) for h in hits]
    return ctx


def _forget_action(memory_id: UUID, content: str) -> ForgetAction:
    return ForgetAction(type="forget", memory_id=str(memory_id), label=action_label(content))


def _forget(ctx: MemoryContext, hits: Sequence[Recalled]) -> MemoryContext:
    ctx["mode"] = "forget"
    ctx["actions"] = [_forget_action(h.id, h.content) for h in hits]
    ctx["in_profile"] = any(in_profile(h.content, ctx.get("profile", "")) for h in hits)
    return ctx


async def _forgettable(memory: MemoryService, user_id: UUID, query: str) -> list[Recalled]:
    return await memory.recall(user_id, query, k=FORGET_K, min_cos=FORGET_MIN_COS, touch=False)


async def _just_mentioned(
    memory: MemoryService, user_id: UUID, earlier: Sequence[Turn]
) -> list[Recalled]:
    """What "it" is: a memory the last reply, or else the message before it, talked about."""
    for role in ("buddy", "user"):
        text = next((t["text"] for t in reversed(earlier) if t["role"] == role), "")
        if text and text != ASK:
            hits = await _forgettable(memory, user_id, text[:EXCHANGE_CHARS])
            if hits:
                return hits
    return []


def _asked_which(earlier: Sequence[Turn]) -> bool:
    return bool(earlier) and earlier[-1]["role"] == "buddy" and earlier[-1]["text"] == ASK


async def _open_offer(
    memory: MemoryService, user_id: UUID, earlier: Sequence[Turn]
) -> list[TurnAction] | None:
    """The Forget buttons of the last few replies that still work. None: no recent request."""
    recent = [t for t in earlier if t["role"] == "buddy"][-OFFER_TURNS:]
    for turn in reversed(recent):
        ids = [UUID(a["memory_id"]) for a in turn.get("actions", []) if a["type"] == "forget"]
        if ids:
            return [_forget_action(m.id, m.content) for m in await memory.find(user_id, ids)]
        if turn["text"] == ASK:
            return []
    return None
