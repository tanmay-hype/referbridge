import pytest

from app.seed_dev import validate_seed_target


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
