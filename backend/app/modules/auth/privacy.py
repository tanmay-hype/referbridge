from __future__ import annotations

from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utc_now
from app.modules.auth.models import User
from app.modules.files.models import CandidateResume
from app.modules.integrations.models import CandidateIntegration
from app.modules.moderation.models import (
    AuditEvent,
    ModerationReport,
    record_audit_event,
)
from app.modules.notifications.models import Notification
from app.modules.onboarding.models import CandidateProfile, ReferrerProfile
from app.modules.referrals.models import ReferralRequest


async def build_data_export(
    session: AsyncSession, user: User
) -> dict[str, Any]:
    candidate = await session.scalar(
        select(CandidateProfile).where(CandidateProfile.user_id == user.id)
    )
    referrer = await session.scalar(
        select(ReferrerProfile).where(ReferrerProfile.user_id == user.id)
    )
    referral_filters = []
    if candidate is not None:
        referral_filters.append(
            ReferralRequest.candidate_profile_id == candidate.id
        )
    if referrer is not None:
        referral_filters.append(ReferralRequest.referrer_profile_id == referrer.id)
    referrals = (
        list(
            await session.scalars(
                select(ReferralRequest)
                .where(or_(*referral_filters))
                .order_by(ReferralRequest.created_at)
            )
        )
        if referral_filters
        else []
    )

    resume = None
    integrations: list[CandidateIntegration] = []
    if candidate is not None:
        resume_record = await session.scalar(
            select(CandidateResume).where(
                CandidateResume.candidate_profile_id == candidate.id
            )
        )
        if resume_record is not None:
            resume = {
                "file_name": "resume.pdf",
                "file_size": resume_record.file_size,
                "created_at": resume_record.created_at,
                "updated_at": resume_record.updated_at,
            }
        integrations = list(
            await session.scalars(
                select(CandidateIntegration)
                .where(CandidateIntegration.candidate_profile_id == candidate.id)
                .order_by(CandidateIntegration.provider)
            )
        )

    notifications = list(
        await session.scalars(
            select(Notification)
            .where(Notification.user_id == user.id)
            .order_by(Notification.created_at)
        )
    )
    reports = list(
        await session.scalars(
            select(ModerationReport)
            .where(
                or_(
                    ModerationReport.reporter_user_id == user.id,
                    ModerationReport.target_user_id == user.id,
                )
            )
            .order_by(ModerationReport.created_at)
        )
    )
    audit_events = list(
        await session.scalars(
            select(AuditEvent)
            .where(AuditEvent.actor_user_id == user.id)
            .order_by(AuditEvent.created_at)
        )
    )

    referral_exports: list[dict[str, Any]] = []
    for referral in referrals:
        is_candidate = (
            candidate is not None
            and referral.candidate_profile_id == candidate.id
        )
        counterparty_alias = None
        counterparty_identity = None
        if is_candidate:
            other_referrer = await session.get(
                ReferrerProfile, referral.referrer_profile_id
            )
            counterparty_alias = (
                other_referrer.public_alias if other_referrer is not None else None
            )
        else:
            other_candidate = await session.get(
                CandidateProfile, referral.candidate_profile_id
            )
            if other_candidate is not None:
                counterparty_alias = other_candidate.public_alias
                if referral.identity_reveal_consented_at is not None:
                    counterparty_user = await session.get(User, other_candidate.user_id)
                    counterparty_identity = {
                        "full_name": other_candidate.full_name,
                        "email": (
                            counterparty_user.email
                            if counterparty_user is not None
                            else None
                        ),
                    }
        referral_exports.append(
            {
                "id": referral.id,
                "your_role": "candidate" if is_candidate else "referrer",
                "counterparty_alias": counterparty_alias,
                "counterparty_identity": counterparty_identity,
                "state": referral.state,
                "target_role": referral.target_role,
                "job_url": referral.job_url,
                "message": referral.message,
                "created_at": referral.created_at,
                "updated_at": referral.updated_at,
                "resolved_at": referral.resolved_at,
                "identity_reveal_consented_at": referral.identity_reveal_consented_at,
            }
        )

    export = {
        "export_version": 1,
        "exported_at": utc_now(),
        "account": {
            "id": user.id,
            "email": user.email,
            "signup_role": user.signup_role,
            "email_verified_at": user.email_verified_at,
            "terms_accepted_at": user.terms_accepted_at,
            "privacy_accepted_at": user.privacy_accepted_at,
            "consent_version": user.consent_version,
            "created_at": user.created_at,
        },
        "candidate_profile": (
            {
                "full_name": candidate.full_name,
                "headline": candidate.headline,
                "location": candidate.location,
                "years_experience": candidate.years_experience,
                "target_roles": candidate.target_roles,
                "skills": candidate.skills,
                "discovery_consent_at": candidate.discovery_consent_at,
                "identity_reveal_consent_at": candidate.identity_reveal_consent_at,
                "created_at": candidate.created_at,
                "updated_at": candidate.updated_at,
            }
            if candidate is not None
            else None
        ),
        "referrer_profile": (
            {
                "full_name": referrer.full_name,
                "job_title": referrer.job_title,
                "company_name": referrer.company_name,
                "work_email": referrer.work_email,
                "company_domain": referrer.company_domain,
                "work_email_verified_at": referrer.work_email_verified_at,
                "paused": referrer.paused,
                "monthly_request_quota": referrer.monthly_request_quota,
                "created_at": referrer.created_at,
                "updated_at": referrer.updated_at,
            }
            if referrer is not None
            else None
        ),
        "resume_metadata": resume,
        "integrations": [
            {
                "provider": integration.provider,
                "username": integration.username,
                "profile_url": integration.profile_url,
                "public_repositories": integration.public_repositories,
                "followers": integration.followers,
                "ranking": integration.ranking,
                "solved_count": integration.solved_count,
                "synced_at": integration.synced_at,
                "created_at": integration.created_at,
                "updated_at": integration.updated_at,
            }
            for integration in integrations
        ],
        "referrals": referral_exports,
        "notifications": [
            {
                "kind": notification.kind,
                "title": notification.title,
                "message": notification.message,
                "created_at": notification.created_at,
                "read_at": notification.read_at,
            }
            for notification in notifications
        ],
        "reports": [
            {
                "role": (
                    "reporter"
                    if report.reporter_user_id == user.id
                    else "reported"
                ),
                "reason": report.reason,
                "details": report.details,
                "status": report.status,
                "created_at": report.created_at,
                "resolved_at": report.resolved_at,
            }
            for report in reports
        ],
        "audit_events": [
            {
                "event_type": event.event_type,
                "entity_type": event.entity_type,
                "entity_id": event.entity_id,
                "details": event.details,
                "created_at": event.created_at,
            }
            for event in audit_events
        ],
    }
    await record_audit_event(
        session,
        actor_user_id=user.id,
        event_type="account.data_exported",
        entity_type="user",
        entity_id=user.id,
    )
    return export
