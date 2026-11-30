from __future__ import annotations

import logging
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limit
from app.core.security import utc_now
from app.db.session import get_db
from app.modules.auth.dependencies import (
    AuthenticatedSession,
    require_authenticated,
    require_csrf,
)
from app.modules.integrations.models import CandidateIntegration
from app.modules.integrations.providers import (
    PROVIDER_LABELS,
    InvalidProfileProviderResponse,
    ProfileFetcher,
    ProfileNotFound,
    ProfileProvider,
    ProfileProviderUnavailable,
    ProfileUsernameInvalid,
)
from app.modules.integrations.schemas import (
    ProfileIntegrationResponse,
    ProfileIntegrationUpdate,
)
from app.modules.onboarding.models import CandidateProfile

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/api/v1/candidate/integrations",
    tags=["candidate integrations"],
)
integration_rate_limit = rate_limit(
    "profile-integrations", limit=12, window_seconds=3600
)


def integration_response(
    integration: CandidateIntegration,
) -> ProfileIntegrationResponse:
    return ProfileIntegrationResponse(
        provider=ProfileProvider(integration.provider),
        username=integration.username,
        profile_url=integration.profile_url,
        public_repositories=integration.public_repositories,
        followers=integration.followers,
        ranking=integration.ranking,
        solved_count=integration.solved_count,
        synced_at=integration.synced_at,
    )


async def candidate_profile_for(
    session: AsyncSession, user_id: UUID
) -> CandidateProfile:
    profile = await session.scalar(
        select(CandidateProfile).where(CandidateProfile.user_id == user_id)
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Save a candidate profile before connecting public profiles.",
        )
    return profile


@router.get("", response_model=list[ProfileIntegrationResponse])
async def list_integrations(
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> list[ProfileIntegrationResponse]:
    profile = await candidate_profile_for(session, authenticated.user.id)
    integrations = await session.scalars(
        select(CandidateIntegration)
        .where(CandidateIntegration.candidate_profile_id == profile.id)
        .order_by(CandidateIntegration.provider)
    )
    return [integration_response(item) for item in integrations]


@router.put(
    "/{provider}",
    response_model=ProfileIntegrationResponse,
    dependencies=[Depends(integration_rate_limit)],
)
async def connect_integration(
    provider: ProfileProvider,
    body: ProfileIntegrationUpdate,
    request: Request,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ProfileIntegrationResponse:
    profile = await candidate_profile_for(session, authenticated.user.id)
    fetcher = cast(ProfileFetcher, request.app.state.profile_fetcher)
    try:
        snapshot = await fetcher.fetch(provider, body.username)
    except ProfileUsernameInvalid as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except ProfileNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No public {PROVIDER_LABELS[provider]} profile was found.",
        ) from exc
    except ProfileProviderUnavailable as exc:
        logger.warning(
            "Public profile provider unavailable",
            extra={"provider": provider.value},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{PROVIDER_LABELS[provider]} is temporarily unavailable. "
            "Your saved profile was not changed.",
        ) from exc
    except InvalidProfileProviderResponse as exc:
        logger.warning(
            "Public profile provider returned an invalid response",
            extra={"provider": provider.value},
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"{PROVIDER_LABELS[provider]} returned an unreadable profile. "
            "Your saved profile was not changed.",
        ) from exc

    integration = await session.scalar(
        select(CandidateIntegration)
        .where(
            CandidateIntegration.candidate_profile_id == profile.id,
            CandidateIntegration.provider == provider.value,
        )
        .with_for_update()
    )
    if integration is None:
        integration = CandidateIntegration(
            candidate_profile_id=profile.id,
            provider=provider.value,
            username=snapshot.username,
            profile_url=snapshot.profile_url,
            synced_at=utc_now(),
        )
        session.add(integration)
    else:
        integration.username = snapshot.username
        integration.profile_url = snapshot.profile_url
        integration.synced_at = utc_now()
    integration.public_repositories = snapshot.public_repositories
    integration.followers = snapshot.followers
    integration.ranking = snapshot.ranking
    integration.solved_count = snapshot.solved_count
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The profile changed concurrently. Please retry.",
        ) from exc
    await session.refresh(integration)
    return integration_response(integration)


@router.delete(
    "/{provider}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_integration(
    provider: ProfileProvider,
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    profile = await candidate_profile_for(session, authenticated.user.id)
    integration = await session.scalar(
        select(CandidateIntegration).where(
            CandidateIntegration.candidate_profile_id == profile.id,
            CandidateIntegration.provider == provider.value,
        )
    )
    if integration is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Connected profile not found.",
        )
    await session.delete(integration)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
