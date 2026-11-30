from __future__ import annotations

import logging
from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.rate_limit import code_confirmation_rate_limit, verification_rate_limit
from app.core.security import utc_now
from app.db.session import get_db
from app.modules.auth.dependencies import (
    AuthenticatedSession,
    require_authenticated,
    require_csrf,
)
from app.modules.auth.email import EmailDeliveryError, EmailSender
from app.modules.auth.email_policy import is_company_email
from app.modules.auth.service import (
    EmailPurpose,
    consume_email_code,
    issue_email_code,
)
from app.modules.onboarding.models import (
    CandidateProfile,
    Company,
    CompanyDomain,
    ReferrerProfile,
)
from app.modules.onboarding.schemas import (
    CandidateProfileResponse,
    CandidateProfileUpdate,
    MessageResponse,
    OnboardingResponse,
    ReferrerProfileResponse,
    ReferrerProfileUpdate,
    WorkEmailConfirm,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/onboarding", tags=["onboarding"])
WORK_EMAIL_PURPOSE: EmailPurpose = "referrer_work_email"
WORK_EMAIL_REQUESTED = (
    "If the work email is eligible, a verification code will be sent."
)
WORK_EMAIL_REJECTED = "The work email code is invalid, expired, or already used."


def settings_for(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def email_sender_for(request: Request) -> EmailSender:
    return cast(EmailSender, request.app.state.email_sender)


def profile_completeness(profile: CandidateProfile) -> int:
    completed = sum(
        (
            bool(profile.full_name.strip()),
            bool(profile.headline.strip()),
            bool(profile.location and profile.location.strip()),
            profile.years_experience is not None,
            bool(profile.target_roles),
            bool(profile.skills),
        )
    )
    return round(completed * 100 / 6)


def candidate_response(profile: CandidateProfile) -> CandidateProfileResponse:
    return CandidateProfileResponse(
        id=profile.id,
        full_name=profile.full_name,
        headline=profile.headline,
        location=profile.location,
        years_experience=profile.years_experience,
        target_roles=profile.target_roles,
        skills=profile.skills,
        discovery_consent_at=profile.discovery_consent_at,
        identity_reveal_consent_at=profile.identity_reveal_consent_at,
        completeness=profile_completeness(profile),
    )


def referrer_response(profile: ReferrerProfile) -> ReferrerProfileResponse:
    verified = (
        profile.work_email_verified_at is not None
        and profile.company_domain_id is not None
    )
    return ReferrerProfileResponse(
        id=profile.id,
        alias=profile.public_alias,
        full_name=profile.full_name,
        job_title=profile.job_title,
        company_name=profile.company_name,
        company_domain=profile.company_domain,
        work_email=profile.work_email,
        work_email_verified_at=profile.work_email_verified_at,
        company_domain_verified=profile.company_domain_id is not None,
        paused=profile.paused,
        monthly_request_quota=profile.monthly_request_quota,
        can_accept_requests=verified and not profile.paused,
    )


async def send_work_code(email: str, code: str, request: Request) -> None:
    try:
        await email_sender_for(request).send_code(email, WORK_EMAIL_PURPOSE, code)
    except EmailDeliveryError as exc:
        logger.exception("Referrer work email delivery failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery is temporarily unavailable. Please retry.",
        ) from exc


@router.get("", response_model=OnboardingResponse)
async def get_onboarding(
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> OnboardingResponse:
    candidate = await session.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == authenticated.user.id
        )
    )
    referrer = await session.scalar(
        select(ReferrerProfile).where(ReferrerProfile.user_id == authenticated.user.id)
    )
    return OnboardingResponse(
        signup_role=authenticated.user.signup_role,
        candidate=candidate_response(candidate) if candidate is not None else None,
        referrer=referrer_response(referrer) if referrer is not None else None,
    )


@router.put("/candidate", response_model=CandidateProfileResponse)
async def save_candidate_profile(
    body: CandidateProfileUpdate,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> CandidateProfileResponse:
    profile = await session.scalar(
        select(CandidateProfile).where(
            CandidateProfile.user_id == authenticated.user.id
        )
    )
    now = utc_now()
    if profile is None:
        profile = CandidateProfile(user_id=authenticated.user.id)
        session.add(profile)

    profile.full_name = body.full_name
    profile.headline = body.headline
    profile.location = body.location or None
    profile.years_experience = body.years_experience
    profile.target_roles = body.target_roles
    profile.skills = body.skills
    profile.discovery_consent_at = (
        profile.discovery_consent_at or now if body.discovery_consent else None
    )
    profile.identity_reveal_consent_at = (
        profile.identity_reveal_consent_at or now
        if body.identity_reveal_consent
        else None
    )
    await session.commit()
    await session.refresh(profile)
    return candidate_response(profile)


@router.put("/referrer", response_model=ReferrerProfileResponse)
async def save_referrer_profile(
    body: ReferrerProfileUpdate,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ReferrerProfileResponse:
    if not is_company_email(authenticated.user.email):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Referrer profiles require an account registered with a "
                "company-issued email address."
            ),
        )
    work_email = str(body.work_email).strip().lower()
    domain = work_email.rsplit("@", maxsplit=1)[1]
    profile = await session.scalar(
        select(ReferrerProfile).where(ReferrerProfile.user_id == authenticated.user.id)
    )
    if profile is None:
        profile = ReferrerProfile(
            user_id=authenticated.user.id,
            full_name=body.full_name,
            job_title=body.job_title,
            company_name=body.company_name,
            work_email=work_email,
            company_domain=domain,
            paused=body.paused,
        )
        session.add(profile)
    else:
        if (
            profile.work_email != work_email
            or profile.company_domain != domain
            or profile.company_name != body.company_name
        ):
            profile.work_email_verified_at = None
            profile.company_domain_id = None
        profile.full_name = body.full_name
        profile.job_title = body.job_title
        profile.company_name = body.company_name
        profile.work_email = work_email
        profile.company_domain = domain
        profile.paused = body.paused

    await session.commit()
    await session.refresh(profile)
    return referrer_response(profile)


@router.post(
    "/referrer/work-email/request",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[verification_rate_limit],
)
async def request_work_email_verification(
    request: Request,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    profile = await session.scalar(
        select(ReferrerProfile).where(ReferrerProfile.user_id == authenticated.user.id)
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Save a referrer profile before verifying a work email",
        )
    if profile.work_email_verified_at is None:
        code = await issue_email_code(
            session,
            authenticated.user,
            WORK_EMAIL_PURPOSE,
            settings_for(request),
            target_email=profile.work_email,
        )
        await session.commit()
        await send_work_code(profile.work_email, code, request)
    return MessageResponse(message=WORK_EMAIL_REQUESTED)


@router.post(
    "/referrer/work-email/confirm",
    response_model=ReferrerProfileResponse,
    dependencies=[code_confirmation_rate_limit],
)
async def confirm_work_email(
    body: WorkEmailConfirm,
    request: Request,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ReferrerProfileResponse:
    profile = await session.scalar(
        select(ReferrerProfile).where(ReferrerProfile.user_id == authenticated.user.id)
    )
    work_email = str(body.work_email).strip().lower()
    if profile is None or profile.work_email != work_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=WORK_EMAIL_REJECTED
        )
    if not await consume_email_code(
        session,
        authenticated.user.id,
        WORK_EMAIL_PURPOSE,
        body.code,
        settings_for(request),
        target_email=work_email,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=WORK_EMAIL_REJECTED
        )

    domain_record = await session.scalar(
        select(CompanyDomain).where(CompanyDomain.domain == profile.company_domain)
    )
    if domain_record is None:
        company = Company(name=profile.company_name)
        session.add(company)
        await session.flush()
        domain_record = CompanyDomain(
            company_id=company.id,
            domain=profile.company_domain,
            verified_at=utc_now(),
        )
        session.add(domain_record)
        await session.flush()
    profile.company_domain_id = domain_record.id
    if domain_record.verified_at is None:
        domain_record.verified_at = utc_now()
    profile.work_email_verified_at = utc_now()
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The work email domain could not be verified. Please retry.",
        ) from exc
    await session.refresh(profile)
    return referrer_response(profile)
