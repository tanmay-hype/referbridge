from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limit
from app.core.security import utc_now
from app.db.session import get_db
from app.modules.auth.dependencies import (
    AuthenticatedSession,
    require_csrf,
    require_moderator,
)
from app.modules.auth.models import AuthSession, User
from app.modules.moderation.models import (
    AuditEvent,
    ModerationReport,
    record_audit_event,
)
from app.modules.notifications.models import Notification
from app.modules.notifications.schemas import (
    AuditEventResponse,
    ReportCreate,
    ReportDecision,
    ReportResponse,
    UserBanRequest,
)
from app.modules.notifications.service import add_notification
from app.modules.onboarding.models import CandidateProfile, ReferrerProfile
from app.modules.referrals.models import ReferralRequest

reports_router = APIRouter(prefix="/api/v1/reports", tags=["reports"])
moderation_router = APIRouter(prefix="/api/v1/moderation", tags=["moderation"])
report_rate_limit = Depends(rate_limit("report-create", limit=5, window_seconds=3600))


@reports_router.post(
    "",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[report_rate_limit],
)
async def create_report(
    body: ReportCreate,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ReportResponse:
    referral = await session.get(ReferralRequest, body.referral_id)
    if referral is None:
        raise HTTPException(status_code=404, detail="Referral request not found")
    candidate = await session.get(CandidateProfile, referral.candidate_profile_id)
    referrer = await session.get(ReferrerProfile, referral.referrer_profile_id)
    if candidate is None or referrer is None:
        raise RuntimeError("Referral request references a missing profile")
    if candidate.user_id == authenticated.user.id:
        target_user_id = referrer.user_id
    elif referrer.user_id == authenticated.user.id:
        target_user_id = candidate.user_id
    else:
        raise HTTPException(status_code=404, detail="Referral request not found")

    existing = await session.scalar(
        select(ModerationReport.id).where(
            ModerationReport.reporter_user_id == authenticated.user.id,
            ModerationReport.referral_request_id == referral.id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A report for this referral has already been submitted",
        )
    report = ModerationReport(
        reporter_user_id=authenticated.user.id,
        target_user_id=target_user_id,
        referral_request_id=referral.id,
        reason=body.reason,
        details=body.details,
    )
    session.add(report)
    await session.flush()
    await record_audit_event(
        session,
        actor_user_id=authenticated.user.id,
        event_type="report.created",
        entity_type="moderation_report",
        entity_id=report.id,
        details={"reason": body.reason},
    )
    await session.commit()
    await session.refresh(report)
    return ReportResponse.model_validate(
        {
            "id": report.id,
            "referral_id": report.referral_request_id,
            "reporter_user_id": report.reporter_user_id,
            "target_user_id": report.target_user_id,
            "reason": report.reason,
            "details": report.details,
            "status": report.status,
            "created_at": report.created_at,
            "resolved_at": report.resolved_at,
        }
    )


@moderation_router.get("/reports", response_model=list[ReportResponse])
async def list_reports(
    _: Annotated[AuthenticatedSession, Depends(require_moderator)],
    session: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[
        str, Query(alias="status", pattern="^(open|resolved|dismissed)$")
    ] = "open",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[ReportResponse]:
    rows = await session.scalars(
        select(ModerationReport)
        .where(ModerationReport.status == status_filter)
        .order_by(ModerationReport.created_at, ModerationReport.id)
        .limit(limit)
    )
    return [
        ReportResponse.model_validate(
            {
                "id": report.id,
                "referral_id": report.referral_request_id,
                "reporter_user_id": report.reporter_user_id,
                "target_user_id": report.target_user_id,
                "reason": report.reason,
                "details": report.details,
                "status": report.status,
                "created_at": report.created_at,
                "resolved_at": report.resolved_at,
            }
        )
        for report in rows
    ]


@moderation_router.post("/reports/{report_id}/decision", response_model=ReportResponse)
async def decide_report(
    report_id: UUID,
    body: ReportDecision,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ReportResponse:
    if not authenticated.user.is_moderator:
        raise HTTPException(status_code=403, detail="Moderator access required")
    report = await session.scalar(
        select(ModerationReport)
        .where(ModerationReport.id == report_id)
        .with_for_update()
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.status != "open":
        raise HTTPException(status_code=409, detail="Report is already closed")
    report.status = "resolved" if body.decision == "resolve" else "dismissed"
    report.resolved_at = utc_now()
    await record_audit_event(
        session,
        actor_user_id=authenticated.user.id,
        event_type=(
            "report.resolved" if body.decision == "resolve" else "report.dismissed"
        ),
        entity_type="moderation_report",
        entity_id=report.id,
        details={"status": report.status},
    )
    await session.commit()
    await session.refresh(report)
    return ReportResponse.model_validate(
        {
            "id": report.id,
            "referral_id": report.referral_request_id,
            "reporter_user_id": report.reporter_user_id,
            "target_user_id": report.target_user_id,
            "reason": report.reason,
            "details": report.details,
            "status": report.status,
            "created_at": report.created_at,
            "resolved_at": report.resolved_at,
        }
    )


@moderation_router.post("/users/{user_id}/ban", status_code=status.HTTP_204_NO_CONTENT)
async def ban_user(
    user_id: UUID,
    body: UserBanRequest,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    if not authenticated.user.is_moderator:
        raise HTTPException(status_code=403, detail="Moderator access required")
    if user_id == authenticated.user.id:
        raise HTTPException(status_code=409, detail="Moderators cannot ban themselves")
    target = await session.scalar(
        select(User).where(User.id == user_id).with_for_update()
    )
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if target.is_moderator:
        raise HTTPException(
            status_code=409, detail="Moderator accounts cannot be banned"
        )
    if body.expires_at is not None and (
        body.expires_at.tzinfo is None or body.expires_at <= utc_now()
    ):
        raise HTTPException(
            status_code=422, detail="Ban expiry must be a future timezone-aware date"
        )
    target.banned_at = utc_now()
    target.ban_reason = body.reason
    target.ban_expires_at = body.expires_at
    await session.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == target.id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=utc_now())
    )
    await record_audit_event(
        session,
        actor_user_id=authenticated.user.id,
        event_type="user.banned",
        entity_type="user",
        entity_id=target.id,
        details={"reason": body.reason},
    )
    await add_notification(
        session,
        target.id,
        "account.banned",
        "Account access restricted",
        (
            "Your ReferBridge account has been restricted. Contact support if you "
            "believe this is an error."
        ),
    )
    await session.commit()


@moderation_router.post(
    "/users/{user_id}/unban", status_code=status.HTTP_204_NO_CONTENT
)
async def unban_user(
    user_id: UUID,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    if not authenticated.user.is_moderator:
        raise HTTPException(status_code=403, detail="Moderator access required")
    target = await session.scalar(
        select(User).where(User.id == user_id).with_for_update()
    )
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    target.banned_at = None
    target.ban_reason = None
    target.ban_expires_at = None
    await record_audit_event(
        session,
        actor_user_id=authenticated.user.id,
        event_type="user.unbanned",
        entity_type="user",
        entity_id=target.id,
    )
    await session.commit()


@moderation_router.get("/audit", response_model=list[AuditEventResponse])
async def list_audit_events(
    _: Annotated[AuthenticatedSession, Depends(require_moderator)],
    session: Annotated[AsyncSession, Depends(get_db)],
    before_id: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[AuditEventResponse]:
    query = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)
    if before_id is not None:
        query = query.where(AuditEvent.id < before_id)
    events = await session.scalars(query)
    return [AuditEventResponse.model_validate(event) for event in events]


@moderation_router.get("/metrics", response_model=dict[str, int])
async def operational_metrics(
    _: Annotated[AuthenticatedSession, Depends(require_moderator)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, int]:
    now = utc_now()
    pending_referrals = await session.scalar(
        select(func.count(ReferralRequest.id)).where(ReferralRequest.state == "pending")
    )
    open_reports = await session.scalar(
        select(func.count(ModerationReport.id)).where(ModerationReport.status == "open")
    )
    queued_emails = await session.scalar(
        select(func.count(Notification.id)).where(
            Notification.email_sent_at.is_(None),
            Notification.email_attempts < 5,
            Notification.expires_at > now,
        )
    )
    active_bans = await session.scalar(
        select(func.count(User.id)).where(
            User.banned_at.is_not(None),
            (User.ban_expires_at.is_(None) | (User.ban_expires_at > now)),
        )
    )
    return {
        "pending_referrals": pending_referrals or 0,
        "open_reports": open_reports or 0,
        "queued_notification_emails": queued_emails or 0,
        "active_bans": active_bans or 0,
    }
