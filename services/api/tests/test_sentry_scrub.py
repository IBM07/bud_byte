from typing import Any

import pytest
from pydantic import SecretStr

from budbyte_api.observability import scrub_event
from budbyte_api.settings import Settings

TOKEN = "1234567890:AAH" + "y" * 32


def test_scrub_event_removes_bot_tokens_everywhere() -> None:
    event: dict[str, Any] = {
        "message": f"failed bot{TOKEN}",
        "exception": {"values": [{"value": f"POST https://api.telegram.org/bot{TOKEN}/x"}]},
        "breadcrumbs": {"values": [{"data": {"url": f"https://api.telegram.org/bot{TOKEN}/y"}}]},
        "extra": {"nested": [f"{TOKEN}", 3, None]},
    }
    out = scrub_event(event, {})
    assert out is not None
    assert TOKEN not in repr(out)
    assert out["extra"]["nested"][1] == 3


def test_init_sentry_scrubs_transactions_too(monkeypatch: pytest.MonkeyPatch) -> None:
    # Sampled performance transactions skip before_send; they carry request.url as well.
    import budbyte_api.observability as obs

    seen: dict[str, Any] = {}
    monkeypatch.setattr(obs.sentry_sdk, "init", lambda **kw: seen.update(kw))  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    obs.init_sentry(Settings(environment="test", sentry_dsn=SecretStr("https://k@o0.ingest.io/1")))
    for hook in ("before_send", "before_send_transaction", "before_breadcrumb"):
        req = {"url": "https://a/tg/webhook/s3cr3t", "method": "POST"}
        out = seen[hook]({"request": req}, {})
        assert out["request"] == {"url": "https://a/tg/webhook/[REDACTED]", "method": "POST"}


def test_scrub_event_redacts_secret_named_headers() -> None:
    event: dict[str, Any] = {
        "request": {
            "headers": {
                "x-telegram-bot-api-secret-token": "header-secret-456",
                "content-type": "application/json",
            }
        }
    }
    headers = scrub_event(event, {})["request"]["headers"]
    assert headers["x-telegram-bot-api-secret-token"] == "[REDACTED]"
    assert headers["content-type"] == "application/json"


def test_scrub_event_removes_webhook_path_secret_from_request_url() -> None:
    event: dict[str, Any] = {"request": {"url": "https://api.example.com/tg/webhook/s3cr3t"}}
    out = scrub_event(event, {})
    assert out["request"]["url"] == "https://api.example.com/tg/webhook/[REDACTED]"


def test_sentry_events_never_carry_local_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    # Frame locals can hold the plain database URL (password included) when a worker crashes.
    import sentry_sdk
    from sentry_sdk.transport import Transport

    import budbyte_api.observability as obs

    sent: list[dict[str, Any]] = []

    class Memory(Transport):
        def capture_envelope(self, envelope: Any) -> None:
            for item in envelope.items:
                event = item.get_event()
                if event is not None:
                    sent.append(event)

    real_init = sentry_sdk.init
    monkeypatch.setattr(obs.sentry_sdk, "init", lambda **kw: real_init(**kw, transport=Memory))  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    obs.init_sentry(Settings(environment="test", sentry_dsn=SecretStr("https://k@o0.ingest.io/1")))
    # Built at runtime, like a real settings value, so source context can't contain it.
    password = "".join(reversed("drowssap-bd-2retnuh"))
    try:
        db_url = f"postgresql://user:{password}@db/neondb"
        try:
            raise RuntimeError("worker crashed")
        except RuntimeError as exc:
            assert db_url  # keeps the local alive in this frame
            sentry_sdk.capture_exception(exc)
        sentry_sdk.flush()
    finally:
        sentry_sdk.get_client().close()
        # No dsn argument means sentry reads SENTRY_DSN; clear it so the reset stays offline.
        monkeypatch.delenv("SENTRY_DSN", raising=False)
        real_init()  # back to a disabled client for the other tests
    assert sent, "no event captured"
    assert password not in repr(sent)
    frames = [f for e in sent for v in e["exception"]["values"] for f in v["stacktrace"]["frames"]]
    assert frames
    assert all("vars" not in f for f in frames)
