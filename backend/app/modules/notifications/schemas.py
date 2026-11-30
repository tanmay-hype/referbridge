from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.modules.auth.schemas import AuthRequest

ReportReason = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=32)
]
ReportDetails = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=20, max_length=2000)
]


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    title: str
    message: str
    created_at: datetime
    read_at: datetime | None


class ReportCreate(AuthRequest):
    referral_id: UUID
    reason: Literal["abuse", "spam", "privacy", "other"]
    details: ReportDetails


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    referral_id: UUID | None
    reporter_user_id: UUID | None
    target_user_id: UUID | None
    reason: str
    details: str
    status: str
    created_at: datetime
    resolved_at: datetime | None


class ReportDecision(AuthRequest):
    decision: Literal["resolve", "dismiss"]


class UserBanRequest(AuthRequest):
    reason: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=5, max_length=300)
    ]
    expires_at: datetime | None = None


class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: UUID | None
    event_type: str
    entity_type: str
    entity_id: str | None
    details: dict[str, str]
    created_at: datetime
