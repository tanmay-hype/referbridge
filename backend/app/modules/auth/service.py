from __future__ import annotations

import secrets
from typing import Any, Literal, cast
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import (
    EMAIL_CODE_TTL,
    MAX_EMAIL_CODE_ATTEMPTS,
    hash_email_code,
    new_email_code,
    utc_now,
)
from app.modules.auth.models import EmailToken, User

EmailPurpose = Literal["email_verification", "password_reset", "referrer_work_email"]


async def issue_email_code(
    session: AsyncSession,
    user: User,
    purpose: EmailPurpose,
    settings: Settings,
    *,
    target_email: str | None = None,
) -> str:
    now = utc_now()
    await session.execute(
        delete(EmailToken).where(
            EmailToken.user_id == user.id,
            EmailToken.purpose == purpose,
        )
    )
    code = new_email_code()
    session.add(
        EmailToken(
            user_id=user.id,
            purpose=purpose,
            code_hash=hash_email_code(code, settings.app_secret_key),
            target_email=target_email,
            attempts=0,
            expires_at=now + EMAIL_CODE_TTL,
        )
    )
    return code


async def consume_email_code(
    session: AsyncSession,
    user_id: UUID,
    purpose: EmailPurpose,
    code: str,
    settings: Settings,
    *,
    target_email: str | None = None,
) -> bool:
    now = utc_now()
    token = await session.scalar(
        select(EmailToken)
        .where(
            EmailToken.user_id == user_id,
            EmailToken.purpose == purpose,
            EmailToken.consumed_at.is_(None),
            EmailToken.expires_at > now,
            EmailToken.attempts < MAX_EMAIL_CODE_ATTEMPTS,
        )
        .with_for_update()
    )
    if token is None:
        return False
    if token.target_email != target_email:
        return False

    expected_hash = hash_email_code(code, settings.app_secret_key)
    if not secrets.compare_digest(token.code_hash, expected_hash):
        await session.execute(
            update(EmailToken)
            .where(
                EmailToken.id == token.id,
                EmailToken.consumed_at.is_(None),
                EmailToken.attempts < MAX_EMAIL_CODE_ATTEMPTS,
            )
            .values(attempts=EmailToken.attempts + 1)
        )
        await session.commit()
        return False

    consumed = await session.execute(
        delete(EmailToken).where(
            EmailToken.id == token.id,
            EmailToken.consumed_at.is_(None),
            EmailToken.expires_at > now,
            EmailToken.attempts < MAX_EMAIL_CODE_ATTEMPTS,
        )
    )
    return cast(CursorResult[Any], consumed).rowcount == 1
