import pytest
from pydantic import EmailStr, TypeAdapter

from app.seed_dev import SEED_ACCOUNTS, validate_seed_target


def test_seed_account_emails_are_accepted_by_auth_schema() -> None:
    email_adapter = TypeAdapter(EmailStr)

    for account in SEED_ACCOUNTS:
        assert email_adapter.validate_python(account.email) == account.email


def test_seed_target_requires_development_and_loopback_database() -> None:
    with pytest.raises(ValueError, match="APP_ENV=development"):
        validate_seed_target(
            "production", "postgresql+asyncpg://user:pass@localhost/app"
        )
    with pytest.raises(ValueError, match="loopback"):
        validate_seed_target(
            "development", "postgresql+asyncpg://user:pass@db.example/app"
        )

    validate_seed_target("development", "postgresql+asyncpg://user:pass@127.0.0.1/app")
