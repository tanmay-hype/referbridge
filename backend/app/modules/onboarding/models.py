from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime
from app.modules.blind_view.serializers import new_public_alias


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"
    __table_args__ = (
        CheckConstraint(
            "years_experience IS NULL OR years_experience BETWEEN 0 AND 70",
            name="years_experience_range",
        ),
        Index("ix_candidate_profiles_user_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    public_alias: Mapped[str] = mapped_column(
        String(42), unique=True, default=lambda: new_public_alias("candidate")
    )
    full_name: Mapped[str] = mapped_column(String(120))
    headline: Mapped[str] = mapped_column(String(180))
    location: Mapped[str | None] = mapped_column(String(120), nullable=True)
    years_experience: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_roles: Mapped[list[str]] = mapped_column(JSON, default=list)
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    discovery_consent_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), nullable=True
    )
    identity_reveal_consent_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now()
    )


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=func.now()
    )


class CompanyDomain(Base):
    __tablename__ = "company_domains"
    __table_args__ = (Index("ix_company_domains_company_id", "company_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    company_id: Mapped[UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE")
    )
    domain: Mapped[str] = mapped_column(String(253), unique=True)
    verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=func.now()
    )


class ReferrerProfile(Base):
    __tablename__ = "referrer_profiles"
    __table_args__ = (
        CheckConstraint(
            "monthly_request_quota BETWEEN 1 AND 100",
            name="monthly_request_quota_range",
        ),
        Index("ix_referrer_profiles_company_domain_id", "company_domain_id"),
        Index("ix_referrer_profiles_user_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    public_alias: Mapped[str] = mapped_column(
        String(42), unique=True, default=lambda: new_public_alias("referrer")
    )
    full_name: Mapped[str] = mapped_column(String(120))
    job_title: Mapped[str] = mapped_column(String(120))
    company_name: Mapped[str] = mapped_column(String(160))
    work_email: Mapped[str] = mapped_column(String(320))
    company_domain: Mapped[str] = mapped_column(String(253))
    company_domain_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("company_domains.id", ondelete="SET NULL"), nullable=True
    )
    work_email_verified_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), nullable=True
    )
    paused: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    monthly_request_quota: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5"
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now()
    )
