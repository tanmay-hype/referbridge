import pytest

from app.core.config import Settings


def test_production_requires_secret_and_authenticated_tls_email(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("APP_SECRET_KEY", raising=False)
    with pytest.raises(ValueError, match="APP_SECRET_KEY"):
        Settings.from_env()

    monkeypatch.setenv("APP_SECRET_KEY", "a-unique-production-secret-key-0123456789")
    monkeypatch.setenv("SMTP_USERNAME", "mailer")
    monkeypatch.setenv("SMTP_PASSWORD", "test-only-password")
    monkeypatch.setenv("SMTP_USE_TLS", "true")
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://referbridge.example")
    with pytest.raises(ValueError, match="HTTPS browser origins"):
        Settings.from_env()

    monkeypatch.setenv("ALLOWED_ORIGINS", "https://referbridge.example")
    monkeypatch.setenv("FILE_STORAGE_ENDPOINT_URL", "https://storage.internal.example")
    monkeypatch.setenv(
        "FILE_STORAGE_PUBLIC_ENDPOINT_URL", "https://files.referbridge.example"
    )
    monkeypatch.setenv("FILE_STORAGE_ACCESS_KEY", "referbridge-storage")
    monkeypatch.setenv("FILE_STORAGE_SECRET_KEY", "a" * 40)
    production_settings = Settings.from_env()
    assert production_settings.secure_cookies
