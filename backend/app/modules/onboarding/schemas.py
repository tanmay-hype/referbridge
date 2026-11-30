from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.modules.auth.schemas import AuthRequest

ProfileText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
CompanyName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)
]
Headline = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=180)
]
Skill = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)
]
WorkOtp = Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]


class CandidateProfileUpdate(AuthRequest):
    full_name: ProfileText
    headline: Headline
    location: Annotated[
        str | None, StringConstraints(strip_whitespace=True, max_length=120)
    ] = None
    years_experience: int | None = Field(default=None, ge=0, le=70)
    target_roles: list[Skill] = Field(default_factory=list, max_length=5)
    skills: list[Skill] = Field(default_factory=list, max_length=12)
    discovery_consent: bool
    identity_reveal_consent: bool


class CandidateProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    headline: str
    location: str | None
    years_experience: int | None
    target_roles: list[str]
    skills: list[str]
    discovery_consent_at: datetime | None
    identity_reveal_consent_at: datetime | None
    completeness: int


class ReferrerProfileUpdate(AuthRequest):
    full_name: ProfileText
    job_title: ProfileText
    company_name: CompanyName
    work_email: EmailStr
    paused: bool


class WorkEmailConfirm(AuthRequest):
    work_email: EmailStr
    code: WorkOtp


class ReferrerProfileResponse(BaseModel):
    id: UUID
    alias: str
    full_name: str
    job_title: str
    company_name: str
    company_domain: str
    work_email: EmailStr
    work_email_verified_at: datetime | None
    company_domain_verified: bool
    paused: bool
    monthly_request_quota: int
    can_accept_requests: bool


class OnboardingResponse(BaseModel):
    signup_role: Literal["candidate", "referrer"]
    candidate: CandidateProfileResponse | None
    referrer: ReferrerProfileResponse | None


class MessageResponse(BaseModel):
    message: str
