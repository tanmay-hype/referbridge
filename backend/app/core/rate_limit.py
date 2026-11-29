from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Awaitable, Callable
from typing import cast

from fastapi import Depends, HTTPException, Request, status
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import Settings

SLIDING_WINDOW_SCRIPT = """
local now = redis.call('TIME')
local now_ms = now[1] * 1000 + math.floor(now[2] / 1000)
local window_ms = tonumber(ARGV[1])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now_ms - window_ms)
local count = redis.call('ZCARD', KEYS[1])
if count >= tonumber(ARGV[2]) then
    return 0
end
redis.call('ZADD', KEYS[1], now_ms, now_ms .. '-' .. ARGV[3])
redis.call('PEXPIRE', KEYS[1], window_ms)
return 1
"""


def rate_limit(name: str, *, limit: int, window_seconds: int) -> Callable[..., object]:
    async def enforce(request: Request) -> None:
        redis: Redis = request.app.state.redis
        settings: Settings = request.app.state.settings
        address = request.client.host if request.client else "unknown"
        address_hash = hmac.new(
            settings.app_secret_key.encode(), address.encode(), hashlib.sha256
        ).hexdigest()[:24]
        try:
            allowed = await cast(
                Awaitable[int],
                redis.eval(
                    SLIDING_WINDOW_SCRIPT,
                    1,
                    f"auth-rate:{name}:{address_hash}",
                    window_seconds * 1000,
                    limit,
                    secrets.token_hex(8),
                ),
            )
        except RedisError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service temporarily unavailable",
            ) from exc
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many attempts. Try again later.",
                headers={"Retry-After": str(window_seconds)},
            )

    return enforce


register_rate_limit = Depends(rate_limit("register", limit=5, window_seconds=3600))
login_rate_limit = Depends(rate_limit("login", limit=10, window_seconds=900))
verification_rate_limit = Depends(
    rate_limit("verification", limit=5, window_seconds=3600)
)
password_reset_rate_limit = Depends(
    rate_limit("password-reset", limit=5, window_seconds=3600)
)
code_confirmation_rate_limit = Depends(
    rate_limit("code-confirmation", limit=10, window_seconds=900)
)
