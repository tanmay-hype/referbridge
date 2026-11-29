from __future__ import annotations

import secrets
from typing import Literal


def new_public_alias(kind: Literal["candidate", "referrer"]) -> str:
    return f"{kind}-{secrets.token_hex(16)}"
