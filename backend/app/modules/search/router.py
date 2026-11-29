from __future__ import annotations

from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.session import get_db
from app.modules.auth.dependencies import AuthenticatedSession, require_authenticated
from app.modules.onboarding.models import (
    CandidateProfile,
    CompanyDomain,
    ReferrerProfile,
)
from app.modules.referrals.schemas import BlindReferrerCard, DiscoveryPage
from app.modules.search.cursor import InvalidCursor, decode_cursor, encode_cursor

router = APIRouter(prefix="/api/v1/discovery", tags=["discovery"])


@router.get("/referrers", response_model=DiscoveryPage)
async def discover_referrers(
    request: Request,
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
    session: Annotated[AsyncSession, Depends(get_db)],
    company: Annotated[str | None, Query(max_length=160)] = None,
    job_title: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
) -> DiscoveryPage:
    settings = cast(Settings, request.app.state.settings)
    if company is not None and not company.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Company filter cannot be blank",
        )
    if job_title is not None and not job_title.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Job title filter cannot be blank",
        )
    candidate = await session.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == authenticated.user.id
        )
    )
    if candidate is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Complete candidate onboarding before discovery",
        )
    if candidate.discovery_consent_at is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Enable discovery consent before browsing referrers",
        )

    statement = (
        select(
            ReferrerProfile.public_alias,
            ReferrerProfile.job_title,
            ReferrerProfile.company_name,
            ReferrerProfile.created_at,
            ReferrerProfile.id,
        )
        .join(
            CompanyDomain,
            CompanyDomain.id == ReferrerProfile.company_domain_id,
        )
        .where(
            ReferrerProfile.user_id != authenticated.user.id,
            ReferrerProfile.paused.is_(False),
            ReferrerProfile.work_email_verified_at.is_not(None),
            CompanyDomain.verified_at.is_not(None),
        )
    )
    if company is not None:
        statement = statement.where(
            func.lower(ReferrerProfile.company_name).contains(company.strip().lower())
        )
    if job_title is not None:
        statement = statement.where(
            func.lower(ReferrerProfile.job_title).contains(job_title.strip().lower())
        )
    if cursor:
        try:
            cursor_id = decode_cursor(cursor, settings.app_secret_key)
        except InvalidCursor as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid pagination cursor",
            ) from exc
        statement = statement.where(ReferrerProfile.id > cursor_id)

    rows = (
        await session.execute(
            statement.order_by(ReferrerProfile.id.asc()).limit(limit + 1)
        )
    ).all()
    has_more = len(rows) > limit
    page_rows = rows[:limit]
    items = [
        BlindReferrerCard(
            alias=row.public_alias,
            job_title=row.job_title,
            company_name=row.company_name,
        )
        for row in page_rows
    ]
    next_cursor = None
    if has_more and page_rows:
        last = page_rows[-1]
        next_cursor = encode_cursor(last.id, settings.app_secret_key)
    return DiscoveryPage(items=items, next_cursor=next_cursor)
