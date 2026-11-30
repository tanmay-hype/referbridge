from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utc_now
from app.modules.notifications.models import Notification

NOTIFICATION_TTL = timedelta(days=90)


async def add_notification(
    session: AsyncSession,
    user_id: UUID,
    kind: str,
    title: str,
    message: str,
) -> Notification:
    now = utc_now()
    notification = Notification(
        user_id=user_id,
        kind=kind,
        title=title,
        message=message,
        expires_at=now + NOTIFICATION_TTL,
        email_next_attempt_at=now,
    )
    session.add(notification)
    return notification


def notification_payload(notification: Notification) -> dict[str, Any]:
    return {
        "id": notification.id,
        "kind": notification.kind,
        "title": notification.title,
        "message": notification.message,
        "created_at": notification.created_at.isoformat(),
        "read_at": (
            notification.read_at.isoformat()
            if notification.read_at is not None
            else None
        ),
    }
