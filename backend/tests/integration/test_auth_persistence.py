from __future__ import annotations

import asyncio
import os
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.security import hash_csrf_token, hash_session_token, utc_now
from app.modules.auth.models import AuthSession, EmailToken, User


def test_postgres_persists_and_cascades_auth_records() -> None:
    database_url = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://referbridge:local-only-change-me"
        "@localhost:5432/referbridge",
    )
    suffix = uuid4().hex

    async def verify_records() -> None:
        engine = create_async_engine(database_url, pool_pre_ping=True)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as session:
            user = User(
                email=f"auth-persistence-{suffix}@example.com",
                password_hash="test-hash",
                email_verified_at=utc_now(),
                terms_accepted_at=utc_now(),
                privacy_accepted_at=utc_now(),
                consent_version="test",
            )
            session.add(user)
            await session.flush()
            user_id = user.id
            session.add_all(
                [
                    AuthSession(
                        user_id=user_id,
                        token_hash=hash_session_token(suffix),
                        csrf_hash=hash_csrf_token(suffix),
                        expires_at=utc_now() + timedelta(days=1),
                    ),
                    EmailToken(
                        user_id=user_id,
                        purpose="email_verification",
                        code_hash=hash_csrf_token(suffix),
                        expires_at=utc_now() + timedelta(minutes=15),
                    ),
                ]
            )
            await session.commit()
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(AuthSession)
                    .where(AuthSession.user_id == user_id)
                )
                == 1
            )
            await session.delete(user)
            await session.commit()
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(AuthSession)
                    .where(AuthSession.user_id == user_id)
                )
                == 0
            )
            assert (
                await session.scalar(
                    select(func.count())
                    .select_from(EmailToken)
                    .where(EmailToken.user_id == user_id)
                )
                == 0
            )
        await engine.dispose()

    asyncio.run(verify_records())
