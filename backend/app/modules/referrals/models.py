from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime


class ReferralRequest(Base):
    __tablename__ = "referral_requests"
    __table_args__ = (
        CheckConstraint(
            "state IN ('pending', 'accepted', 'declined', 'withdrawn')",
            name="state_valid",
        ),
        CheckConstraint(
            "length(message) >= 20 AND length(message) <= 1200",
            name="message_length",
        ),
        Index(
            "ix_referral_requests_referrer_state_created",
            "referrer_profile_id",
            "state",
            "created_at",
        ),
        Index(
            "ix_referral_requests_candidate_created",
            "candidate_profile_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    candidate_profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    referrer_profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("referrer_profiles.id", ondelete="CASCADE")
    )
    state: Mapped[str] = mapped_column(
        String(16), default="pending", server_default="pending"
    )
    target_role: Mapped[str] = mapped_column(String(120))
    job_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    message: Mapped[str] = mapped_column(String(1200))
    identity_reveal_consented_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
