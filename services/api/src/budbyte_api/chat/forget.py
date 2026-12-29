"""The one way to forget memories: the Memory page, the chat button and Telegram all use it."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    from budbyte_api.chat.service import ChatService
    from budbyte_api.memory.service import MemoryService


async def forget_memories(
    chat: ChatService, memory: MemoryService, user_id: UUID, ids: list[UUID]
) -> int:
    """Delete memories and stop the buddy reading the chat so far, which holds the same words
    (live issue 21). Raises ``TurnBusy``, with nothing deleted, while a reply is being written.

    The memory goes last: if a step fails it is still there, so trying again finishes the job."""
    found = await memory.find(user_id, ids)
    if not found:
        return 0
    # Older versions go too, and the chats they came from may be summarised.
    since = await memory.first_saved(user_id, ids) or min(m.created_at for m in found)
    await chat.hide_history(str(user_id))
    await memory.episodes.drop_summaries(user_id, since=since)
    return await memory.forget(user_id, ids)
