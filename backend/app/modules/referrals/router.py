from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limit
from app.core.security import utc_now
from app.db.session import get_db
from app.modules.auth.dependencies import (
    AuthenticatedSession,
    require_authenticated,
    require_csrf,
)
from app.modules.auth.models import User
from app.modules.moderation.models import record_audit_event
from app.modules.notifications.service import add_notification
from app.modules.onboarding.models import (
    CandidateProfile,
    CompanyDomain,
    ReferrerProfile,
)
from app.modules.referrals.models import ReferralRequest
from app.modules.referrals.schemas import (
    BlindCandidateProfile,
    BlindReferrerCard,
    CandidateReferralResponse,
    ReferralCreateResponse,
    ReferralDecisionRequest,
    ReferralIdentityConsentRequest,
    ReferralIdentityConsentResponse,
    ReferralRequestCreate,
    ReferrerReferralResponse,
    RequestState,
)

router = APIRouter(prefix="/api/v1/referrals", tags=["referrals"])
PENDING = "pending"
ACCEPTED = "accepted"
DECLINED = "declined"
WITHDRAWN = "withdrawn"
referral_creation_rate_limit = Depends(
    rate_limit("referral-create", limit=10, window_seconds=3600)
)


def current_month_start(now: datetime) -> datetime:
    return datetime(now.year, now.month, 1, tzinfo=UTC)


def request_state(value: str) -> RequestState:
    return cast(RequestState, value)


def candidate_referral_response(
    referral: ReferralRequest, referrer: ReferrerProfile
) -> CandidateReferralResponse:
    return CandidateReferralResponse(
        id=referral.id,
        state=request_state(referral.state),
        target_role=referral.target_role,
        job_url=referral.job_url,
        message=referral.message,
        created_at=referral.created_at,
        updated_at=referral.updated_at,
        referrer=BlindReferrerCard(
            alias=referrer.public_alias,
            job_title=referrer.job_title,
            company_name=referrer.company_name,
        ),
        can_withdraw=referral.state == PENDING,
        can_share_identity=(
            referral.state == ACCEPTED and referral.identity_reveal_consented_at is None
        ),
        identity_reveal_consented_at=referral.identity_reveal_consented_at,
    )


async def require_candidate_profile(
    session: AsyncSession, user_id: UUID
) -> CandidateProfile:
    profile = await session.scalar(
        select(CandidateProfile)
        .where(CandidateProfile.user_id == user_id)
        .with_for_update()
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Complete candidate onboarding before using referral requests",
        )
    if profile.discovery_consent_at is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Enable discovery consent before submitting a referral request",
        )
    return profile


async def require_eligible_referrer(
    session: AsyncSession, profile: ReferrerProfile
) -> None:
    if (
        profile.paused
        or profile.work_email_verified_at is None
        or profile.company_domain_id is None
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This referrer is not currently accepting requests",
        )
    domain = await session.get(CompanyDomain, profile.company_domain_id)
    if domain is None or domain.verified_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This referrer's company domain is not verified",
        )


@router.post(
    "",
    response_model=ReferralCreateResponse,
    status_code=201,
    dependencies=[referral_creation_rate_limit],
)
async def create_referral_request(
    body: ReferralRequestCreate,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ReferralCreateResponse:
    candidate = await require_candidate_profile(session, authenticated.user.id)
    referrer = await session.scalar(
        select(ReferrerProfile)
        .where(ReferrerProfile.public_alias == body.referrer_alias)
        .with_for_update()
    )
    if referrer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Referrer not found"
        )
    if referrer.user_id == authenticated.user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot request a referral from your own profile",
        )
    await require_eligible_referrer(session, referrer)

    existing_pending = await session.scalar(
        select(ReferralRequest.id).where(
            ReferralRequest.candidate_profile_id == candidate.id,
            ReferralRequest.referrer_profile_id == referrer.id,
            ReferralRequest.state == PENDING,
        )
    )
    if existing_pending is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have a pending request to this referrer",
        )

    now = utc_now()
    count_this_month = await session.scalar(
        select(func.count(ReferralRequest.id)).where(
            ReferralRequest.referrer_profile_id == referrer.id,
            ReferralRequest.created_at >= current_month_start(now),
        )
    )
    if (count_this_month or 0) >= referrer.monthly_request_quota:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This referrer has reached their monthly request limit",
        )

    referral = ReferralRequest(
        candidate_profile_id=candidate.id,
        referrer_profile_id=referrer.id,
        state=PENDING,
        target_role=body.target_role,
        job_url=str(body.job_url) if body.job_url else None,
        message=body.message,
    )
    session.add(referral)
    await session.flush()
    await add_notification(
        session,
        referrer.user_id,
        "referral.received",
        "New referral request",
        "A candidate has sent you a referral request. Review it in your inbox.",
    )
    await record_audit_event(
        session,
        actor_user_id=authenticated.user.id,
        event_type="referral.created",
        entity_type="referral_request",
        entity_id=referral.id,
        details={"state": PENDING},
    )
    await session.commit()
    await session.refresh(referral)
    return ReferralCreateResponse(
        id=referral.id,
        state=request_state(PENDING),
        target_role=referral.target_role,
        created_at=referral.created_at,
        message="Your referral request was sent.",
    )


@router.get("", response_model=list[CandidateReferralResponse])
async def list_candidate_requests(
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[CandidateReferralResponse]:
    candidate = await session.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == authenticated.user.id
        )
    )
    if candidate is None:
        return []
    rows = (
        await session.execute(
            select(ReferralRequest, ReferrerProfile)
            .join(
                ReferrerProfile,
                ReferrerProfile.id == ReferralRequest.referrer_profile_id,
            )
            .where(ReferralRequest.candidate_profile_id == candidate.id)
            .order_by(ReferralRequest.created_at.desc(), ReferralRequest.id.desc())
            .limit(limit)
        )
    ).all()
    return [
        candidate_referral_response(referral, referrer) for referral, referrer in rows
    ]


@router.get("/inbox", response_model=list[ReferrerReferralResponse])
async def list_referrer_inbox(
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[ReferrerReferralResponse]:
    referrer = await session.scalar(
        select(ReferrerProfile)
        .where(ReferrerProfile.user_id == authenticated.user.id)
        .with_for_update()
    )
    if referrer is None:
        return []
    rows = (
        await session.execute(
            select(ReferralRequest, CandidateProfile)
            .join(
                CandidateProfile,
                CandidateProfile.id == ReferralRequest.candidate_profile_id,
            )
            .where(ReferralRequest.referrer_profile_id == referrer.id)
            .order_by(ReferralRequest.created_at.desc(), ReferralRequest.id.desc())
            .limit(limit)
        )
    ).all()
    result: list[ReferrerReferralResponse] = []
    for referral, candidate in rows:
        candidate_name = None
        candidate_email = None
        if referral.identity_reveal_consented_at is not None:
            user = await session.get(User, candidate.user_id)
            if user is not None:
                candidate_name = candidate.full_name
                candidate_email = user.email
        result.append(
            ReferrerReferralResponse(
                id=referral.id,
                state=request_state(referral.state),
                target_role=referral.target_role,
                job_url=referral.job_url,
                message=referral.message,
                created_at=referral.created_at,
                updated_at=referral.updated_at,
                candidate=BlindCandidateProfile(
                    alias=candidate.public_alias,
                    headline=candidate.headline,
                    location=candidate.location,
                    years_experience=candidate.years_experience,
                    target_roles=candidate.target_roles,
                    skills=candidate.skills,
                ),
                candidate_name=candidate_name,
                candidate_email=candidate_email,
                identity_reveal_consented_at=referral.identity_reveal_consented_at,
                can_decide=referral.state == PENDING,
            )
        )
    return result


@router.post("/{referral_id}/decision", response_model=ReferrerReferralResponse)
async def decide_referral_request(
    referral_id: UUID,
    body: ReferralDecisionRequest,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ReferrerReferralResponse:
    referrer = await session.scalar(
        select(ReferrerProfile).where(ReferrerProfile.user_id == authenticated.user.id)
    )
    if referrer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Request not found"
        )
    referral = await session.scalar(
        select(ReferralRequest)
        .where(
            ReferralRequest.id == referral_id,
            ReferralRequest.referrer_profile_id == referrer.id,
        )
        .with_for_update()
    )
    if referral is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Request not found"
        )
    if referral.state != PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only pending requests can be decided",
        )
    if body.decision == "accept":
        await require_eligible_referrer(session, referrer)
    referral.state = ACCEPTED if body.decision == "accept" else DECLINED
    referral.resolved_at = utc_now()
    candidate = await session.get(CandidateProfile, referral.candidate_profile_id)
    if candidate is None:
        raise RuntimeError("Referral request references a missing candidate profile")
    await add_notification(
        session,
        candidate.user_id,
        f"referral.{referral.state}",
        "Referral request update",
        (
            "Your referral request was accepted."
            if referral.state == ACCEPTED
            else "Your referral request was declined."
        ),
    )
    await record_audit_event(
        session,
        actor_user_id=authenticated.user.id,
        event_type=f"referral.{referral.state}",
        entity_type="referral_request",
        entity_id=referral.id,
        details={"state": referral.state},
    )
    await session.commit()
    await session.refresh(referral)
    candidate_name = None
    candidate_email = None
    if referral.identity_reveal_consented_at is not None:
        user = await session.get(User, candidate.user_id)
        if user is not None:
            candidate_name = candidate.full_name
            candidate_email = user.email
    return ReferrerReferralResponse(
        id=referral.id,
        state=request_state(referral.state),
        target_role=referral.target_role,
        job_url=referral.job_url,
        message=referral.message,
        created_at=referral.created_at,
        updated_at=referral.updated_at,
        candidate=BlindCandidateProfile(
            alias=candidate.public_alias,
            headline=candidate.headline,
            location=candidate.location,
            years_experience=candidate.years_experience,
            target_roles=candidate.target_roles,
            skills=candidate.skills,
        ),
        candidate_name=candidate_name,
        candidate_email=candidate_email,
        identity_reveal_consented_at=referral.identity_reveal_consented_at,
        can_decide=False,
    )


@router.post(
    "/{referral_id}/withdraw",
    response_model=CandidateReferralResponse,
)
async def withdraw_referral_request(
    referral_id: UUID,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> CandidateReferralResponse:
    candidate = await session.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == authenticated.user.id
        )
    )
    if candidate is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Request not found"
        )
    referral = await session.scalar(
        select(ReferralRequest)
        .where(
            ReferralRequest.id == referral_id,
            ReferralRequest.candidate_profile_id == candidate.id,
        )
        .with_for_update()
    )
    if referral is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Request not found"
        )
    if referral.state != PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only pending requests can be withdrawn",
        )
    referral.state = WITHDRAWN
    referral.resolved_at = utc_now()
    referrer = await session.get(ReferrerProfile, referral.referrer_profile_id)
    if referrer is None:
        raise RuntimeError("Referral request references a missing referrer profile")
    await add_notification(
        session,
        referrer.user_id,
        "referral.withdrawn",
        "Referral request withdrawn",
        "A candidate has withdrawn a pending referral request.",
    )
    await record_audit_event(
        session,
        actor_user_id=authenticated.user.id,
        event_type="referral.withdrawn",
        entity_type="referral_request",
        entity_id=referral.id,
        details={"state": WITHDRAWN},
    )
    await session.commit()
    await session.refresh(referral)
    return candidate_referral_response(referral, referrer)


@router.post(
    "/{referral_id}/identity-consent",
    response_model=ReferralIdentityConsentResponse,
)
async def consent_to_identity_reveal(
    referral_id: UUID,
    body: ReferralIdentityConsentRequest,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ReferralIdentityConsentResponse:
    candidate = await session.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == authenticated.user.id
        )
    )
    if candidate is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Request not found"
        )
    referral = await session.scalar(
        select(ReferralRequest)
        .where(
            ReferralRequest.id == referral_id,
            ReferralRequest.candidate_profile_id == candidate.id,
        )
        .with_for_update()
    )
    if referral is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Request not found"
        )
    if referral.state != ACCEPTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Identity can only be shared for an accepted request",
        )
    if referral.identity_reveal_consented_at is None:
        referral.identity_reveal_consented_at = utc_now()
        referrer = await session.get(ReferrerProfile, referral.referrer_profile_id)
        if referrer is None:
            raise RuntimeError("Referral request references a missing referrer profile")
        await add_notification(
            session,
            referrer.user_id,
            "referral.identity_shared",
            "Candidate identity shared",
            (
                "The candidate has consented to share their name and email for this "
                "request."
            ),
        )
        await record_audit_event(
            session,
            actor_user_id=authenticated.user.id,
            event_type="referral.identity_shared",
            entity_type="referral_request",
            entity_id=referral.id,
        )
        await session.commit()
    return ReferralIdentityConsentResponse(
        id=referral.id,
        state=request_state(ACCEPTED),
        identity_reveal_consented_at=referral.identity_reveal_consented_at,
        message=(
            "Your name and email are now available to this referrer. "
            "Information already seen cannot be recalled."
        ),
    )
