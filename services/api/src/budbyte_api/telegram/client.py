"""Minimal async Telegram Bot API client."""

from __future__ import annotations

from types import TracebackType
from typing import Any, Self

import httpx

API_BASE = "https://api.telegram.org"
UPLOAD_TIMEOUT = 60.0


class TelegramError(RuntimeError):
    pass


class TelegramRefusedError(TelegramError):
    """Trying again won't help, e.g. the user blocked the bot."""


class TelegramClient:
    def __init__(self, token: str, *, timeout: float = 10.0) -> None:
        self._token = token
        self._http = httpx.AsyncClient(base_url=f"{API_BASE}/bot{token}", timeout=timeout)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def call(
        self, method: str, payload: dict[str, Any], *, request_timeout: float | None = None
    ) -> Any:
        if request_timeout is None:
            resp = await self._http.post(f"/{method}", json=payload)
        else:
            resp = await self._http.post(f"/{method}", json=payload, timeout=request_timeout)
        return self._result(method, resp)

    @staticmethod
    def _result(method: str, resp: httpx.Response) -> Any:
        data: dict[str, Any] = resp.json()
        if not data.get("ok"):
            # Never include the token-bearing URL in the error.
            refused = data.get("error_code") in (400, 403)
            error = TelegramRefusedError if refused else TelegramError
            raise error(f"{method} failed: {data.get('description', resp.status_code)}")
        return data.get("result")

    @staticmethod
    def _keyboard(buttons: list[list[tuple[str, str]]]) -> dict[str, Any]:
        return {
            "inline_keyboard": [
                [{"text": label, "callback_data": data} for label, data in row] for row in buttons
            ]
        }

    async def send_message(
        self, chat_id: int, text: str, *, buttons: list[list[tuple[str, str]]] | None = None
    ) -> Any:
        """``buttons`` are inline keyboard rows of (label, callback data)."""
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if buttons is not None:
            payload["reply_markup"] = self._keyboard(buttons)
        return await self.call("sendMessage", payload)

    async def send_document(
        self, chat_id: int, name: str, data: bytes, *, caption: str | None = None
    ) -> Any:
        fields = {"chat_id": str(chat_id), **({"caption": caption} if caption else {})}
        resp = await self._http.post(
            "/sendDocument", data=fields, files={"document": (name, data)}, timeout=UPLOAD_TIMEOUT
        )
        return self._result("sendDocument", resp)

    async def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        *,
        buttons: list[list[tuple[str, str]]] | None = None,
    ) -> Any:
        """Replace a message. Without ``buttons`` its inline keyboard goes away."""
        payload: dict[str, Any] = {"chat_id": chat_id, "message_id": message_id, "text": text}
        if buttons:
            payload["reply_markup"] = self._keyboard(buttons)
        return await self.call("editMessageText", payload)

    async def answer_callback_query(self, callback_id: str) -> Any:
        """Stop the button's loading spinner."""
        return await self.call("answerCallbackQuery", {"callback_query_id": callback_id})

    async def send_chat_action(self, chat_id: int, action: str = "typing") -> Any:
        return await self.call("sendChatAction", {"chat_id": chat_id, "action": action})

    async def delete_webhook(self) -> Any:
        return await self.call("deleteWebhook", {"drop_pending_updates": False})

    async def get_updates(
        self, offset: int | None, *, wait_seconds: int = 25
    ) -> list[dict[str, Any]]:
        """Long-poll. The HTTP timeout outlasts the server-side wait."""
        payload: dict[str, Any] = {
            "timeout": wait_seconds,
            "allowed_updates": ["message", "callback_query"],
        }
        if offset is not None:
            payload["offset"] = offset
        result: list[dict[str, Any]] = await self.call(
            "getUpdates", payload, request_timeout=wait_seconds + 10.0
        )
        return result

    async def set_webhook(self, url: str, secret_token: str) -> Any:
        return await self.call(
            "setWebhook",
            {
                "url": url,
                "secret_token": secret_token,
                "allowed_updates": ["message", "callback_query"],
                "drop_pending_updates": True,
            },
        )
