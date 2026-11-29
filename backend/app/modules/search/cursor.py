from __future__ import annotations

import base64
import hashlib
import hmac
from uuid import UUID


class InvalidCursor(ValueError):
    pass


def encode_cursor(item_id: UUID, secret: str) -> str:
    value = str(item_id)
    signature = hmac.new(secret.encode(), value.encode(), hashlib.sha256).digest()[:16]
    signed_value = (
        value.encode() + b"." + base64.urlsafe_b64encode(signature).rstrip(b"=")
    )
    token = base64.urlsafe_b64encode(signed_value).decode()
    return token.rstrip("=")


def decode_cursor(cursor: str, secret: str) -> UUID:
    if len(cursor) > 512:
        raise InvalidCursor("Invalid pagination cursor")
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode())
        value, signature_token = decoded.split(b".", maxsplit=1)
        signature = base64.urlsafe_b64decode(
            signature_token + b"=" * (-len(signature_token) % 4)
        )
        expected = hmac.new(secret.encode(), value, hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(signature, expected):
            raise InvalidCursor("Invalid pagination cursor")
        return UUID(value.decode())
    except (ValueError, UnicodeDecodeError) as exc:
        raise InvalidCursor("Invalid pagination cursor") from exc
