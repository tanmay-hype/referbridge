from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any, cast

from sqlalchemy import delete, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.database import postgres_ssl_context
from app.core.security import utc_now
from app.modules.auth.email import EmailDeliveryError, EmailSender, SMTPEmailSender
from app.modules.auth.models import AuthSession, EmailToken, User
from app.modules.notifications.models import Notification

logger = logging.getLogger("referbridge.phase6.worker")
EMAIL_MAX_ATTEMPTS = 5


async def run_once(
    factory: async_sessionmaker[AsyncSession], sender: EmailSender
) -> dict[str, int]:
    now = utc_now()
    async with factory() as session:
        expired_sessions = await session.execute(
            delete(AuthSession).where(
                (AuthSession.expires_at <= now)
                | (AuthSession.revoked_at <= now - timedelta(days=30))
            )
        )
        expired_tokens = await session.execute(
            delete(EmailToken).where(EmailToken.expires_at <= now)
        )
        expired_notifications = await session.execute(
            delete(Notification).where(Notification.expires_at <= now)
        )
        await session.commit()
        expired_counts = {
            "sessions": cast(CursorResult[Any], expired_sessions).rowcount or 0,
            "tokens": cast(CursorResult[Any], expired_tokens).rowcount or 0,
            "notifications": cast(CursorResult[Any], expired_notifications).rowcount
            or 0,
        }

    async with factory() as session:
        notification_ids = list(
            await session.scalars(
                select(Notification.id)
                .where(
                    Notification.email_sent_at.is_(None),
                    Notification.email_attempts < EMAIL_MAX_ATTEMPTS,
                    Notification.email_next_attempt_at <= now,
                    Notification.expires_at > now,
                )
                .order_by(Notification.id)
                .limit(50)
            )
        )

    for notification_id in notification_ids:
        async with factory() as session:
            notification = await session.scalar(
                select(Notification)
                .where(Notification.id == notification_id)
                .with_for_update(skip_locked=True)
            )
            if (
                notification is None
                or notification.email_sent_at is not None
                or notification.email_attempts >= EMAIL_MAX_ATTEMPTS
            ):
                continue
            user = await session.get(User, notification.user_id)
            if user is None:
                await session.delete(notification)
                await session.commit()
                continue
            try:
                await sender.send_notification(
                    user.email, notification.title, notification.message
                )
            except EmailDeliveryError:
                notification.email_attempts += 1
                notification.email_next_attempt_at = now + timedelta(
                    seconds=min(3600, 30 * (2 ** (notification.email_attempts - 1)))
                )
                logger.exception(
                    "Notification email delivery failed for notification id %s",
                    notification.id,
                )
            else:
                notification.email_attempts += 1
                notification.email_sent_at = utc_now()
            await session.commit()
    return expired_counts


async def run_worker() -> None:
    settings = Settings.from_env()
    engine = create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
        connect_args={"ssl": postgres_ssl_context()}
        if settings.app_env == "production"
        else {},
    )
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    sender = SMTPEmailSender(settings)
    try:
        while True:
            removed = await run_once(factory, sender)
            if any(removed.values()):
                logger.info("Expired records removed: %s", removed)
            await asyncio.sleep(10)
    finally:
        await engine.dispose()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
