from __future__ import annotations

import asyncio
import secrets
import sys
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.security import hash_password, utc_now
from app.modules.auth.models import User
from app.modules.onboarding.models import (
    CandidateProfile,
    Company,
    CompanyDomain,
    ReferrerProfile,
)

CONSENT_VERSION = "referbridge-v1"
LOCAL_DATABASE_HOSTS = {"localhost", "127.0.0.1", "::1"}


@dataclass(frozen=True)
class SeedAccount:
    email: str
    full_name: str
    profile_type: Literal["candidate", "referrer"]
    moderator: bool = False


SEED_ACCOUNTS = (
    SeedAccount("candidate.one@example.test", "Jordan Lee", "candidate"),
    SeedAccount("candidate.two@example.test", "Morgan Chen", "candidate"),
    SeedAccount(
        "candidate.moderator@example.test",
        "Taylor Admin",
        "candidate",
        moderator=True,
    ),
    SeedAccount("referrer.one@example.test", "Riley Patel", "referrer"),
    SeedAccount("referrer.two@example.test", "Casey Kim", "referrer"),
    SeedAccount(
        "referrer.moderator@example.test",
        "Avery Admin",
        "referrer",
        moderator=True,
    ),
)


def validate_seed_target(app_env: str, database_url: str) -> None:
    if app_env != "development":
        raise ValueError(
            "Development seed data can only be created with APP_ENV=development"
        )
    host = make_url(database_url).host
    if host not in LOCAL_DATABASE_HOSTS:
        raise ValueError(
            "Development seeding is restricted to a loopback database host"
        )


async def seed_development_accounts(settings: Settings) -> dict[str, str]:
    validate_seed_target(settings.app_env, settings.database_url)
    passwords = {account.email: secrets.token_urlsafe(24) for account in SEED_ACCOUNTS}
    engine = create_async_engine(settings.database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    try:
        async with factory.begin() as session:
            existing_emails = set(
                await session.scalars(
                    select(User.email).where(
                        User.email.in_([account.email for account in SEED_ACCOUNTS])
                    )
                )
            )
            if existing_emails:
                raise ValueError(
                    "Seed addresses already exist; refusing to reset or reveal "
                    "existing account credentials."
                )

            now = utc_now()
            users = [
                User(
                    email=account.email,
                    password_hash=hash_password(passwords[account.email]),
                    signup_role=account.profile_type,
                    email_verified_at=now,
                    is_moderator=account.moderator,
                    terms_accepted_at=now,
                    privacy_accepted_at=now,
                    consent_version=CONSENT_VERSION,
                )
                for account in SEED_ACCOUNTS
            ]
            session.add_all(users)
            await session.flush()

            company = Company(name="Example Test Company")
            session.add(company)
            await session.flush()
            domain = CompanyDomain(
                company_id=company.id,
                domain="example.test",
                verified_at=now,
            )
            session.add(domain)
            await session.flush()

            for account, user in zip(SEED_ACCOUNTS, users, strict=True):
                if account.profile_type == "candidate":
                    session.add(
                        CandidateProfile(
                            user_id=user.id,
                            full_name=account.full_name,
                            headline=("Software engineer exploring new opportunities"),
                            location="Remote",
                            years_experience=5,
                            target_roles=["Software Engineer"],
                            skills=["Python", "TypeScript", "PostgreSQL"],
                            discovery_consent_at=now,
                        )
                    )
                else:
                    session.add(
                        ReferrerProfile(
                            user_id=user.id,
                            full_name=account.full_name,
                            job_title="Senior Software Engineer",
                            company_name=company.name,
                            work_email=account.email,
                            company_domain=domain.domain,
                            company_domain_id=domain.id,
                            work_email_verified_at=now,
                        )
                    )
    finally:
        await engine.dispose()

    return passwords


async def main() -> None:
    if sys.argv[1:] != ["--confirm-local-development"]:
        raise ValueError(
            "Run with --confirm-local-development to create local seed accounts."
        )
    settings = Settings.from_env()
    credentials = await seed_development_accounts(settings)
    print("Created verified development accounts (no OTP authentication bypass).")
    for account in SEED_ACCOUNTS:
        account_type = f"{account.profile_type}"
        if account.moderator:
            account_type += " moderator"
        print(f"{account_type}: {account.email} password={credentials[account.email]}")
    print(
        "Moderator access is the app's existing moderator privilege; "
        "the application has no separate super-admin role."
    )


if __name__ == "__main__":
    asyncio.run(main())
