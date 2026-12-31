from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from budbyte_protocol.messages import (
    PROTOCOL_VERSION,
    Challenge,
    Hello,
    Result,
    parse_from_device,
    parse_from_server,
)


def test_each_side_reads_only_what_the_other_may_send() -> None:
    hello = Hello(protocol=PROTOCOL_VERSION, app_version="0.1.0", device_id=uuid4())
    challenge = Challenge(nonce="abc", at=datetime(2026, 12, 31, tzinfo=UTC))
    assert parse_from_device(hello.model_dump_json()) == hello
    assert parse_from_server(challenge.model_dump_json()) == challenge
    with pytest.raises(ValidationError):
        parse_from_device(challenge.model_dump_json())
    with pytest.raises(ValidationError):
        parse_from_server(hello.model_dump_json())


def test_a_result_code_is_a_short_word_not_free_text() -> None:
    """Codes are logged and shown, so a PC can't put a sentence there."""
    with pytest.raises(ValidationError):
        Result(order_id=uuid4(), ok=False, code="C:/Users/me/secret.txt was not found")
