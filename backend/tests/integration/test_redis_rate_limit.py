from __future__ import annotations

import asyncio
import os
from collections.abc import Awaitable
from typing import cast
from uuid import uuid4

from redis.asyncio import Redis

from app.core.rate_limit import SLIDING_WINDOW_SCRIPT


def test_redis_sliding_window_enforces_limit() -> None:
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    key = f"test:auth-rate:{uuid4().hex}"

    async def verify_limit() -> None:
        redis = Redis.from_url(redis_url, decode_responses=True)
        try:
            first = await cast(
                Awaitable[int],
                redis.eval(SLIDING_WINDOW_SCRIPT, 1, key, 60_000, 2, "first"),
            )
            second = await cast(
                Awaitable[int],
                redis.eval(SLIDING_WINDOW_SCRIPT, 1, key, 60_000, 2, "second"),
            )
            third = await cast(
                Awaitable[int],
                redis.eval(SLIDING_WINDOW_SCRIPT, 1, key, 60_000, 2, "third"),
            )
            assert (first, second, third) == (1, 1, 0)
        finally:
            await redis.delete(key)
            await redis.aclose()

    asyncio.run(verify_limit())
