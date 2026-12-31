"""An order runs only if this server signed it, for this PC, a moment ago."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from budbyte_protocol.actions import FindFile
from budbyte_protocol.signing import (
    BadSignatureError,
    ExpiredError,
    Order,
    SignedOrder,
    UnsupportedError,
    WrongDeviceError,
    challenge_text,
    open_order,
    pair_text,
    private_key_from_text,
    private_key_to_text,
    proves,
    public_key_from_text,
    public_key_to_text,
    sign_order,
    sign_text,
)

NOW = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)
KEY = Ed25519PrivateKey.generate()
PC = uuid4()


def an_order() -> Order:
    return Order(
        id=uuid4(),
        device_id=PC,
        action=FindFile(query="फ़ाइल März"),
        issued_at=NOW,
        expires_at=NOW + timedelta(seconds=60),
    )


def test_round_trip() -> None:
    order = an_order()
    assert open_order(KEY.public_key(), sign_order(KEY, order), device_id=PC, now=NOW) == order


def test_a_changed_order_is_refused() -> None:
    signed = sign_order(KEY, an_order())
    changed = SignedOrder(
        payload=signed.payload.replace("find_file", "find_fil3"), signature=signed.signature
    )
    with pytest.raises(BadSignatureError):
        open_order(KEY.public_key(), changed, device_id=PC, now=NOW)


@pytest.mark.parametrize("signature", ["", "not base64 ü", "AAAA"])
def test_a_nonsense_signature_is_refused(signature: str) -> None:
    signed = SignedOrder(payload=sign_order(KEY, an_order()).payload, signature=signature)
    with pytest.raises(BadSignatureError):
        open_order(KEY.public_key(), signed, device_id=PC, now=NOW)


def test_another_server_is_refused() -> None:
    signed = sign_order(Ed25519PrivateKey.generate(), an_order())
    with pytest.raises(BadSignatureError):
        open_order(KEY.public_key(), signed, device_id=PC, now=NOW)


def test_an_order_for_another_pc_is_refused() -> None:
    with pytest.raises(WrongDeviceError):
        open_order(KEY.public_key(), sign_order(KEY, an_order()), device_id=uuid4(), now=NOW)


def test_an_old_order_is_refused() -> None:
    order = an_order()
    with pytest.raises(ExpiredError):
        open_order(KEY.public_key(), sign_order(KEY, order), device_id=PC, now=order.expires_at)


def test_keys_survive_storage() -> None:
    again = private_key_from_text(private_key_to_text(KEY))
    public = public_key_from_text(public_key_to_text(again.public_key()))
    assert proves(public, "hello", sign_text(KEY, "hello"))


def test_a_pc_proves_itself_for_one_connection_only() -> None:
    proof = sign_text(KEY, challenge_text(PC, "nonce-1"))
    assert proves(KEY.public_key(), challenge_text(PC, "nonce-1"), proof)
    assert not proves(KEY.public_key(), challenge_text(PC, "nonce-2"), proof)
    assert not proves(KEY.public_key(), challenge_text(uuid4(), "nonce-1"), proof)


def test_a_proof_can_never_pass_as_an_order() -> None:
    """Both use signatures, so each kind says what it is for."""
    payload = sign_order(KEY, an_order()).payload
    with pytest.raises(BadSignatureError):
        open_order(
            KEY.public_key(),
            SignedOrder(payload=payload, signature=sign_text(KEY, payload)),
            device_id=PC,
            now=NOW,
        )


def test_a_pairing_proof_is_only_that() -> None:
    assert pair_text("ABCD-EFGH") == "budbyte-pair-v1:ABCDEFGH"
    assert pair_text(" abcd efgh ") == pair_text("ABCD-EFGH")  # typed or shown, the same code


def test_a_refused_order_says_which_one_it_was() -> None:
    order = an_order()
    signed = sign_order(KEY, order)
    with pytest.raises(ExpiredError) as late:
        open_order(KEY.public_key(), signed, device_id=PC, now=order.expires_at)
    assert late.value.order_id == order.id


def test_an_action_this_version_does_not_know() -> None:
    order = an_order()
    payload = order.model_dump_json().replace('"find_file"', '"fly"')
    signed = SignedOrder(payload=payload, signature=sign_text(KEY, "budbyte-order-v1:" + payload))
    with pytest.raises(UnsupportedError) as unknown:
        open_order(KEY.public_key(), signed, device_id=PC, now=NOW)
    assert unknown.value.order_id == order.id
