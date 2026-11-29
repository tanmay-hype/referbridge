from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    EmailStr,
    HttpUrl,
    StringConstraints,
    UrlConstraints,
)

from app.modules.auth.schemas import AuthRequest

RequestState = Literal["pending", "accepted", "declined", "withdrawn"]
Decision = Literal["accept", "decline"]
DisplayName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
RequestMessage = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=20, max_length=1200)
]
TargetRole = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)
]
JobUrl = Annotated[HttpUrl, UrlConstraints(allowed_schemes=["https"])]


class ReferralRequestCreate(AuthRequest):
    referrer_alias: Annotated[
        str, StringConstraints(pattern=r"^referrer-[a-f0-9]{32}$")
    ]
    target_role: TargetRole
    job_url: JobUrl | None = None
    message: RequestMessage


class ReferralDecisionRequest(AuthRequest):
    decision: Decision


class BlindReferrerCard(BaseModel):
    alias: str
    job_title: str
    company_name: str


class BlindCandidateProfile(BaseModel):
    alias: str
    headline: str
    location: str | None
    years_experience: int | None
    target_roles: list[str]
    skills: list[str]


class DiscoveryPage(BaseModel):
    items: list[BlindReferrerCard]
    next_cursor: str | None


class CandidateReferralResponse(BaseModel):
    id: UUID
    state: RequestState
    target_role: str
    job_url: str | None
    message: str
    created_at: datetime
    updated_at: datetime
    referrer: BlindReferrerCard
    can_withdraw: bool
    can_share_identity: bool
    identity_reveal_consented_at: datetime | None


class ReferrerReferralResponse(BaseModel):
    id: UUID
    state: RequestState
    target_role: str
    job_url: str | None
    message: str
    created_at: datetime
    updated_at: datetime
    candidate: BlindCandidateProfile
    candidate_name: DisplayName | None
    candidate_email: EmailStr | None
    identity_reveal_consented_at: datetime | None
    can_decide: bool


class ReferralIdentityConsentRequest(BaseModel):
    consent: Literal[True]


class ReferralIdentityConsentResponse(BaseModel):
    id: UUID
    state: RequestState
    identity_reveal_consented_at: datetime
    message: str


class ReferralCreateResponse(BaseModel):
    id: UUID
    state: RequestState
    target_role: str
    created_at: datetime
    message: str
