from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.security import utc_now
from app.db.session import get_db
from app.modules.auth.dependencies import AuthenticatedSession, require_authenticated
from app.modules.notifications.models import Notification
from app.modules.notifications.schemas import NotificationResponse
from app.modules.notifications.service import notification_payload

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationResponse])
async def list_notifications(
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: int = 50,
) -> list[NotificationResponse]:
    if not 1 <= limit <= 100:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Limit must be between 1 and 100",
        )
    rows = await session.scalars(
        select(Notification)
        .where(
            Notification.user_id == authenticated.user.id,
            Notification.expires_at > utc_now(),
        )
        .order_by(Notification.id.desc())
        .limit(limit)
    )
    return [NotificationResponse.model_validate(row) for row in rows]


@router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_notification_read(
    notification_id: int,
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    notification = await session.scalar(
        select(Notification)
        .where(
            Notification.id == notification_id,
            Notification.user_id == authenticated.user.id,
            Notification.expires_at > utc_now(),
        )
        .with_for_update()
    )
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    if notification.read_at is None:
        notification.read_at = utc_now()
        await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/stream")
async def notification_stream(
    request: Request,
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
) -> StreamingResponse:
    last_event_id = request.headers.get("last-event-id", "0")
    try:
        cursor = max(0, int(last_event_id))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid event cursor") from exc

    factory = cast(async_sessionmaker[AsyncSession], request.app.state.session_factory)
    user_id = authenticated.user.id

    async def events() -> AsyncIterator[str]:
        nonlocal cursor
        for poll in range(60):
            if await request.is_disconnected():
                return
            async with factory() as session:
                notifications = await session.scalars(
                    select(Notification)
                    .where(
                        Notification.user_id == user_id,
                        Notification.id > cursor,
                        Notification.expires_at > utc_now(),
                    )
                    .order_by(Notification.id)
                    .limit(100)
                )
                rows = list(notifications)
            for notification in rows:
                payload = json.dumps(notification_payload(notification))
                yield f"id: {notification.id}\nevent: notification\ndata: {payload}\n\n"
                cursor = notification.id
            if rows:
                return
            if poll % 15 == 14:
                yield ": keep-alive\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",
        },
    )
