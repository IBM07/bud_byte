"""Ed25519 signatures: the server signs orders, and a PC proves who it is on each connection.

A signature covers the exact text that was sent, so nothing is re-serialised before the check,
and every signed text starts with what it is for, so one kind can never pass as another."""

from __future__ import annotations

import base64
import binascii
from datetime import datetime
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from budbyte_protocol.actions import Action

_ORDER = "budbyte-order-v1:"
_CHALLENGE = "budbyte-connect-v1:"
_PAIR = "budbyte-pair-v1:"


class OrderError(Exception):
    """The PC must not run this order."""


class BadSignatureError(OrderError):
    pass


class WrongDeviceError(OrderError):
    pass


class ExpiredError(OrderError):
    def __init__(self, order_id: UUID) -> None:
        super().__init__("expired")
        self.order_id = order_id


class UnsupportedError(OrderError):
    """Ours, but it asks for something this version doesn't know."""

    def __init__(self, order_id: UUID) -> None:
        super().__init__("unsupported")
        self.order_id = order_id


class Order(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    device_id: UUID
    action: Action
    issued_at: AwareDatetime
    expires_at: AwareDatetime


class _Head(BaseModel):
    """What every order has, whatever it asks for."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    id: UUID
    device_id: UUID


class SignedOrder(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    payload: str = Field(max_length=8192)  # the order as JSON, exactly as signed
    signature: str = Field(max_length=200)


def sign_text(key: Ed25519PrivateKey, text: str) -> str:
    return base64.b64encode(key.sign(text.encode())).decode()


def proves(key: Ed25519PublicKey, text: str, signature: str) -> bool:
    try:
        key.verify(base64.b64decode(signature, validate=True), text.encode())
    except (InvalidSignature, binascii.Error, ValueError):
        return False
    return True


def challenge_text(device_id: UUID, nonce: str) -> str:
    return f"{_CHALLENGE}{device_id}:{nonce}"


def plain_code(code: str) -> str:
    """A pairing code as compared: however it was typed, with or without the dash."""
    return "".join(c for c in code.upper() if c.isalnum())


def pair_text(code: str) -> str:
    return _PAIR + plain_code(code)


def sign_order(key: Ed25519PrivateKey, order: Order) -> SignedOrder:
    payload = order.model_dump_json()
    return SignedOrder(payload=payload, signature=sign_text(key, _ORDER + payload))


def open_order(
    key: Ed25519PublicKey, signed: SignedOrder, *, device_id: UUID, now: datetime
) -> Order:
    """The order, once it is proven to be ours, for this PC and still fresh."""
    if not proves(key, _ORDER + signed.payload, signed.signature):
        raise BadSignatureError
    head = _Head.model_validate_json(signed.payload)
    if head.device_id != device_id:
        raise WrongDeviceError
    try:
        order = Order.model_validate_json(signed.payload)
    except ValidationError:
        raise UnsupportedError(head.id) from None
    if now >= order.expires_at:
        raise ExpiredError(order.id)
    return order


def private_key_to_text(key: Ed25519PrivateKey) -> str:
    return base64.b64encode(key.private_bytes_raw()).decode()


def private_key_from_text(text: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(text, validate=True))


def public_key_to_text(key: Ed25519PublicKey) -> str:
    return base64.b64encode(key.public_bytes_raw()).decode()


def public_key_from_text(text: str) -> Ed25519PublicKey:
    return Ed25519PublicKey.from_public_bytes(base64.b64decode(text, validate=True))
