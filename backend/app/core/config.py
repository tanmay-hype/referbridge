from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_env: str
    app_secret_key: str
    database_url: str
    redis_url: str
    smtp_host: str
    smtp_port: int
    smtp_from: str
    smtp_username: str | None
    smtp_password: str | None
    smtp_use_tls: bool
    allowed_origins: tuple[str, ...]
    file_storage_endpoint_url: str
    file_storage_public_endpoint_url: str
    file_storage_access_key: str
    file_storage_secret_key: str
    file_storage_bucket: str
    clamav_host: str
    clamav_port: int

    @classmethod
    def from_env(cls) -> Settings:
        app_env = os.getenv("APP_ENV", "development")
        secret_key = os.getenv(
            "APP_SECRET_KEY", "local-development-key-change-before-deploy"
        )
        if app_env not in {"development", "test", "production"}:
            raise ValueError("APP_ENV must be development, test, or production")
        if app_env == "production" and (
            secret_key == "local-development-key-change-before-deploy"
            or len(secret_key) < 32
        ):
            raise ValueError(
                "APP_SECRET_KEY must be a unique value of at least 32 characters"
            )
        database_url = os.getenv(
            "DATABASE_URL",
            "postgresql+asyncpg://referbridge:local-only-change-me"
            "@localhost:5432/referbridge",
        )
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        smtp_username = os.getenv("SMTP_USERNAME") or None
        smtp_password = os.getenv("SMTP_PASSWORD") or None
        smtp_use_tls = os.getenv("SMTP_USE_TLS", "false").lower() == "true"
        file_storage_endpoint_url = os.getenv(
            "FILE_STORAGE_ENDPOINT_URL", "http://object-storage:8333"
        )
        file_storage_public_endpoint_url = os.getenv(
            "FILE_STORAGE_PUBLIC_ENDPOINT_URL", "http://localhost:9000"
        )
        file_storage_access_key = os.getenv(
            "FILE_STORAGE_ACCESS_KEY", "local-storage-key"
        )
        file_storage_secret_key = os.getenv(
            "FILE_STORAGE_SECRET_KEY", "local-storage-secret-change-me"
        )
        file_storage_bucket = os.getenv("FILE_STORAGE_BUCKET", "referbridge-private")
        clamav_host = os.getenv("CLAMAV_HOST", "clamav")
        clamav_port = int(os.getenv("CLAMAV_PORT", "3310"))

        origins = tuple(
            origin.strip()
            for origin in os.getenv(
                "ALLOWED_ORIGINS",
                "http://localhost:3000,http://127.0.0.1:3000",
            ).split(",")
            if origin.strip()
        )
        if app_env == "production" and (
            not smtp_use_tls
            or not smtp_username
            or not smtp_password
            or not database_url.startswith("postgresql+asyncpg://")
            or "local-only-change-me" in database_url
            or not redis_url.startswith("rediss://")
            or not origins
            or any(not origin.startswith("https://") for origin in origins)
            or not file_storage_endpoint_url.startswith("https://")
            or not file_storage_public_endpoint_url.startswith("https://")
            or file_storage_access_key == "local-storage-key"
            or file_storage_secret_key == "local-storage-secret-change-me"
            or len(file_storage_secret_key) < 32
            or not file_storage_bucket
            or not clamav_host
            or not 1 <= clamav_port <= 65535
        ):
            raise ValueError(
                "Production requires authenticated TLS email, HTTPS browser origins "
                "and object-storage endpoints, and a unique storage secret"
            )
        return cls(
            app_env=app_env,
            app_secret_key=secret_key,
            database_url=os.getenv(
                "DATABASE_URL", database_url
            ),
            redis_url=redis_url,
            smtp_host=os.getenv("SMTP_HOST", "localhost"),
            smtp_port=int(os.getenv("SMTP_PORT", "1025")),
            smtp_from=os.getenv("SMTP_FROM", "ReferBridge <noreply@referbridge.local>"),
            smtp_username=smtp_username,
            smtp_password=smtp_password,
            smtp_use_tls=smtp_use_tls,
            allowed_origins=origins,
            file_storage_endpoint_url=file_storage_endpoint_url,
            file_storage_public_endpoint_url=file_storage_public_endpoint_url,
            file_storage_access_key=file_storage_access_key,
            file_storage_secret_key=file_storage_secret_key,
            file_storage_bucket=file_storage_bucket,
            clamav_host=clamav_host,
            clamav_port=clamav_port,
        )

    @property
    def secure_cookies(self) -> bool:
        return self.app_env == "production"
