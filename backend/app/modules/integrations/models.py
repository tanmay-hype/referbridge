from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime


class CandidateIntegration(Base):
    __tablename__ = "candidate_integrations"
    __table_args__ = (
        CheckConstraint(
            "provider IN ('github', 'leetcode', 'hackerrank', 'hackerearth')",
            name="provider_supported",
        ),
        UniqueConstraint(
            "candidate_profile_id",
            "provider",
            name="candidate_profile_provider",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    candidate_profile_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "candidate_profiles.id",
            name="fk_candidate_integrations_profile",
            ondelete="CASCADE",
        )
    )
    provider: Mapped[str] = mapped_column(String(20))
    username: Mapped[str] = mapped_column(String(40))
    profile_url: Mapped[str] = mapped_column(String(255))
    public_repositories: Mapped[int | None] = mapped_column(Integer, nullable=True)
    followers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ranking: Mapped[int | None] = mapped_column(Integer, nullable=True)
    solved_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    synced_at: Mapped[datetime] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now()
    )
