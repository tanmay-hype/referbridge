from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Final

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

PASSWORDS: Final = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
DUMMY_PASSWORD_HASH: Final = PASSWORDS.hash("not-a-real-account-password")
SESSION_TTL: Final = timedelta(days=30)
EMAIL_CODE_TTL: Final = timedelta(minutes=15)
MAX_EMAIL_CODE_ATTEMPTS: Final = 5


def hash_password(password: str) -> str:
    return PASSWORDS.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return PASSWORDS.verify(password_hash, password)
    except VerificationError:
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def hash_csrf_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def hash_email_code(code: str, secret: str) -> str:
    return hmac.new(secret.encode(), code.encode(), hashlib.sha256).hexdigest()


def new_email_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def utc_now() -> datetime:
    return datetime.now(UTC)


def token_expiration() -> datetime:
    return utc_now() + EMAIL_CODE_TTL
