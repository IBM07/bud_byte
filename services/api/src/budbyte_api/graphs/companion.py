"""Companion node: the buddy voice. Streams through the gateway (task "agent")."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any, cast

import structlog
from langchain_core.runnables import RunnableConfig
from langgraph.config import get_stream_writer

from budbyte_api.graphs.prompts import load_prompt, prompt_version, split_sections
from budbyte_api.graphs.state import AgentState, Route, Turn
from budbyte_api.llm.types import (
    AllProvidersFailed,
    ChatMessage,
    LLMGateway,
    LLMRequest,
    QuotaExhausted,
    TextDelta,
    Tier,
)

log = structlog.get_logger()

HISTORY_TURNS = 20
CLARIFY_BELOW = 0.6
COMPANION_TEMPERATURE = 0.6
COMPANION_MAX_TOKENS = 1200  # includes hidden reasoning tokens on gpt-oss
NOT_YET_BUILT = frozenset(
    {"memory_save", "memory_recall", "commitment", "context_restore", "desktop_action"}
)

# Fixed templates: no LLM, so they never contain the canary and never claim an action.
APOLOGY_TEMPLATE = (
    "Sorry, I'm having trouble thinking right now. Give me a few minutes and try again. "
    "Your message is still here."
)
QUOTA_TEMPLATE = (
    "I'm on a tight budget right now, so I can't think deeply {when}. I still logged your message."
)
QUOTA_TEMPLATE_NO_TIME = (
    "I'm on a tight budget right now, so I can't think deeply for a while. "
    "I still logged your message."
)


def quota_reply(retry_at: datetime | None) -> str:
    if retry_at is None:
        return QUOTA_TEMPLATE_NO_TIME
    at = retry_at.astimezone(UTC)
    if (at.hour, at.minute, at.second) == (0, 0, 0):
        return QUOTA_TEMPLATE.format(when="until midnight UTC")
    return QUOTA_TEMPLATE.format(when="until " + at.strftime("%H:%M UTC on %b %d"))


def _situation(route: Route | None) -> str:
    if route is None or route.confidence < CLARIFY_BELOW:
        return "clarify" if route is not None else "chat"
    if route.intent in NOT_YET_BUILT:
        return "coming_soon"
    if route.intent == "help":
        return "help"
    return "chat"


def system_prompt(route: Route | None, canary: str) -> str:
    base, sections = split_sections(load_prompt("companion"))
    note = sections[_situation(route)]
    return f"{base}\n\n{note}".replace("{canary}", canary)


def build_messages(turns: Sequence[Turn], route: Route | None, canary: str) -> list[ChatMessage]:
    recent = list(turns)[-HISTORY_TURNS:]
    while recent and recent[0]["role"] != "user":
        recent = recent[1:]
    messages: list[ChatMessage] = [{"role": "system", "content": system_prompt(route, canary)}]
    for t in recent:
        role = "user" if t["role"] == "user" else "assistant"
        messages.append({"role": role, "content": t["text"]})
    return messages


def companion_request(
    turns: Sequence[Turn], route: Route | None, canary: str, user_id: str | None
) -> LLMRequest:
    """The one request shape used by production and by the injection eval."""
    return LLMRequest(
        task="agent",
        messages=build_messages(turns, route, canary),
        user_id=user_id,
        temperature=COMPANION_TEMPERATURE,
        max_tokens=COMPANION_MAX_TOKENS,
        prompt_version=prompt_version("companion"),
        trace_name="companion",
    )


async def collect_reply(gateway: LLMGateway, req: LLMRequest) -> tuple[str, Tier]:
    """Run the companion request to completion (used by evals and tests)."""
    parts: list[str] = []
    tier: Tier = "full"
    async for event in gateway.stream(req):
        if isinstance(event, TextDelta):
            parts.append(event.text)
        else:
            tier = event.result.tier
    return "".join(parts), tier


def make_companion_node(
    gateway: LLMGateway,
    *,
    canary: str,
    clock: Callable[[], datetime],
    new_id: Callable[[], str],
) -> Any:
    async def companion(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
        write = get_stream_writer()
        failure = state.get("failure")
        tier: Tier = state.get("tier", "full")
        parts: list[str] = []

        if failure is not None:
            retry_at = failure["retry_at"]
            text = (
                quota_reply(datetime.fromisoformat(retry_at) if retry_at else None)
                if failure["kind"] == "quota"
                else APOLOGY_TEMPLATE
            )
            tier = failure["tier"]
            write({"delta": text})
            parts.append(text)
        else:
            user_id = (config.get("configurable") or {}).get("user_id")
            req = companion_request(state.get("messages", []), state.get("route"), canary, user_id)
            try:
                async for event in gateway.stream(req):
                    if isinstance(event, TextDelta):
                        parts.append(event.text)
                        write({"delta": event.text})
                    else:
                        tier = event.result.tier
            except (QuotaExhausted, AllProvidersFailed) as exc:
                if parts:  # cut off mid-reply: keep what the user already saw
                    log.warning("companion.stream_cut", error=type(exc).__name__)
                elif isinstance(exc, QuotaExhausted):
                    tier = cast(Tier, exc.tier)
                    text = quota_reply(exc.retry_at)
                    write({"delta": text})
                    parts.append(text)
                else:
                    tier = "no_llm"
                    write({"delta": APOLOGY_TEMPLATE})
                    parts.append(APOLOGY_TEMPLATE)

        buddy: Turn = {
            "id": new_id(),
            "role": "buddy",
            "text": "".join(parts),
            "at": clock().isoformat(),
            "channel": _last_channel(state),
        }
        return {"messages": [buddy], "tier": tier}

    return companion


def _last_channel(state: AgentState) -> str:
    for turn in reversed(state.get("messages", [])):
        if turn["role"] == "user":
            return turn["channel"]
    return "web"
