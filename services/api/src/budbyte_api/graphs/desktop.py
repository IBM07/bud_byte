"""Desktop node: turns a request for the user's PC into a question, a start, or a plain no.

Its reply is written by code (``desktop.replies``) and no model writes one after it, so BudByte
can't claim something happened on the PC. Any failure means nothing ran, and says so. Never log
names or message text."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Any
from uuid import NAMESPACE_OID, UUID, uuid5

import structlog
from langchain_core.runnables import RunnableConfig
from pydantic import ValidationError

from budbyte_api.desktop import replies
from budbyte_api.graphs.desktop_parser import (
    ParsedDesktop,
    PcNames,
    desktop_request,
    read_request,
)
from budbyte_api.graphs.state import AgentState, DesktopContext, Turn, readable
from budbyte_api.llm.types import LLMGateway
from budbyte_protocol.actions import Action, parse_action

if TYPE_CHECKING:  # type-only: the service reaches back to the chat through the job queue
    from budbyte_api.desktop.service import DesktopService
    from budbyte_api.models import Device

log = structlog.get_logger()

MIN_CONFIDENCE = 0.6
REASON_CHARS = 200
_LISTS = {"open_app": "apps", "open_folder": "folders", "open_site": "sites"}

_YES = {"yes", "yeah", "yep", "yup", "ok", "okay", "sure", "approve", "approved", "allow", "go"}
_YES_OR_NO = _YES | {"always", "confirm", "no", "nope", "deny", "cancel", "don't", "dont", "stop"}
_AROUND = frozenset(
    ["do", "it", "please", "pls", "ahead", "that", "now", "thanks", "and", "just", "this", "one"]
)


def wants_desktop(state: AgentState) -> bool:
    route = state.get("route")
    return (
        state.get("failure") is None
        and route is not None
        and route.intent == "desktop_action"
        and route.confidence >= MIN_CONFIDENCE
    )


def typed_answer(text: str, history: Sequence[Turn], channel: str) -> str | None:
    """What to say to "yes" typed under an open question. Only a button answers those."""
    if not history or history[-1].get("pc") != "asked":
        return None
    words = re.findall(r"[a-z']+", text.replace("\u2019", "'").lower())
    if _YES_OR_NO.isdisjoint(words) or not (_YES_OR_NO | _AROUND).issuperset(words):
        return None
    return replies.use_the_buttons(channel)


def make_desktop_node(gateway: LLMGateway, desktop: DesktopService | None) -> Any:
    async def run(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
        configurable = config.get("configurable") or {}
        turns = readable(state.get("messages", []), state.get("forgotten_at"))
        turn = next((t for t in reversed(turns) if t["role"] == "user"), None)
        raw_uid = configurable.get("user_id")
        if desktop is None or turn is None or raw_uid is None:
            return {"desktop": None}
        # Fail closed: somebody else's words never reach the PC, not even as a question.
        if configurable.get("trust") != "trusted":
            return {"desktop": _say(replies.forwarded())}
        try:
            return {"desktop": await _handle(gateway, desktop, turns, turn, UUID(str(raw_uid)))}
        except Exception as exc:  # quota, providers or the database
            log.warning("desktop.node_failed", error=type(exc).__name__)
            return {"desktop": _say(replies.not_understood())}

    return run


def _say(text: str) -> DesktopContext:
    return DesktopContext(mode="told", text=text)


async def _handle(
    gateway: LLMGateway, desktop: DesktopService, turns: list[Turn], turn: Turn, user_id: UUID
) -> DesktopContext | None:
    from budbyte_api.desktop.service import Asked, Refused

    owner = await desktop.owner(user_id)
    if owner is None or not desktop.may_use(owner.user):
        return _say(replies.not_available())
    channel = turn["channel"]
    if not owner.devices:
        return _say(replies.no_pc(channel))
    req = desktop_request(
        turn["text"],
        [PcNames(d.name, _lists(d)) for d in owner.devices],
        last_buddy=next((t["text"] for t in reversed(turns) if t["role"] == "buddy"), None),
        user_id=str(user_id),
    )
    parsed = await read_request(gateway, req)
    log.info("desktop.read", kind=parsed.kind, blocked=parsed.blocked)
    if parsed.blocked:
        return _say(replies.blocked())
    if parsed.kind is None:
        return None
    picked = pick_pc(parsed.device, [d.name for d in owner.devices])
    if isinstance(picked, str):
        return _say(picked)
    device = owner.devices[picked]
    action = to_action(parsed, device.name, _lists(device))
    if isinstance(action, str):
        return _say(action)
    telegram = channel == "telegram"
    got = await desktop.request(
        owner.user,
        device,
        action,
        channel="telegram" if telegram else "web",
        reason=turn["text"][:REASON_CHARS],
        chat_id=owner.chat_id if telegram else None,
        # The same for every run of this turn: a restart in the middle must not ask twice.
        action_id=uuid5(NAMESPACE_OID, f"desktop:{user_id}:{turn['id']}"),
    )
    if isinstance(got, Refused):
        return _say(got.text)
    asked = isinstance(got, Asked)
    text = got.text if asked else replies.approved(got.action)
    if asked and not telegram:
        text += f"\n\n{replies.where_to_answer()}"
    if parsed.more:
        text += f"\n\n{replies.one_at_a_time()}"
    context = DesktopContext(mode="asked" if asked else "started", text=text)
    if telegram:
        context["actions"] = [
            {
                "type": "desktop",
                "action_id": str(got.action.id),
                "label": got.action.summary,
                "always": got.action.tier == 1 if asked else None,
            }
        ]
    return context


def _lists(device: Device) -> Mapping[str, Sequence[str]]:
    catalog = device.catalog or {}
    return {what: list(catalog.get(what) or []) for what in _LISTS.values()}


def _match[T](said: str, things: Sequence[T], name: Callable[[T], str]) -> T | None:
    """The thing with that name, or the only one whose name holds it."""
    wanted = " ".join(said.casefold().split())
    exact = [t for t in things if name(t).casefold() == wanted]
    if exact:
        return exact[0]
    partly = [t for t in things if len(wanted) >= 3 and wanted in name(t).casefold()]
    return partly[0] if len(partly) == 1 else None


def pick_pc(said: str | None, names: Sequence[str]) -> int | str:
    """Which PC is meant, by its place in ``names``, or what to ask instead."""
    if said is None or not said.strip():
        return 0 if len(names) == 1 else replies.which_pc(names)
    found = _match(said, range(len(names)), lambda i: names[i])
    return found if found is not None else replies.unknown_pc(said, names)


def to_action(parsed: ParsedDesktop, pc: str, lists: Mapping[str, Sequence[str]]) -> Action | str:
    """The exact action, or what to ask instead."""
    kind = parsed.kind
    if kind in _LISTS:
        said = (parsed.name or "").strip()
        # The model may take the wrong list ("open youtube"), so the others are tried too.
        for other in sorted(_LISTS, key=lambda k: k != kind):
            found = _match(said, lists[_LISTS[other]], str) if said else None
            if found is not None:
                return parse_action({"kind": other, "name": found})
        return replies.not_on_the_list(said, pc, lists)
    if kind == "volume":
        level = parsed.level if parsed.op == "set" else None
        fields: dict[str, Any] = {"op": parsed.op, "level": level}
    elif kind == "media":
        fields = {"op": parsed.op}
    elif kind == "find_file":
        fields = {"query": " ".join((parsed.query or "").split())}
    else:
        fields = {}
    try:
        return parse_action({"kind": kind, **fields})
    except ValidationError:
        asks = {"volume": replies.which_level(), "find_file": replies.which_file()}
        return asks.get(str(kind), replies.unsupported())
