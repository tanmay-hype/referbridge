from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from starlette.middleware.base import RequestResponseEndpoint

from app.core.config import Settings
from app.core.database import postgres_ssl_context
from app.db.base import Base
from app.modules.auth.email import EmailSender, SMTPEmailSender
from app.modules.auth.models import AuthSession, EmailToken, User
from app.modules.auth.router import router as auth_router
from app.modules.files.limits import MAX_MULTIPART_OVERHEAD_BYTES, MAX_RESUME_BYTES
from app.modules.files.models import CandidateResume
from app.modules.files.router import router as files_router
from app.modules.files.scanner import ClamAVScanner, MalwareScanner
from app.modules.files.storage import PrivateFileStorage, S3PrivateFileStorage
from app.modules.integrations.models import CandidateIntegration
from app.modules.integrations.providers import ProfileFetcher, PublicProfileFetcher
from app.modules.integrations.router import router as integrations_router
from app.modules.moderation.models import AuditEvent, ModerationReport
from app.modules.moderation.router import moderation_router, reports_router
from app.modules.notifications.models import Notification
from app.modules.notifications.router import router as notifications_router
from app.modules.onboarding.models import (
    CandidateProfile,
    Company,
    CompanyDomain,
    ReferrerProfile,
)
from app.modules.onboarding.router import router as onboarding_router
from app.modules.referrals.models import ReferralRequest
from app.modules.referrals.router import router as referrals_router
from app.modules.search.router import router as discovery_router

_ = (
    Base,
    AuthSession,
    EmailToken,
    User,
    CandidateProfile,
    CandidateResume,
    CandidateIntegration,
    AuditEvent,
    ModerationReport,
    Notification,
    Company,
    CompanyDomain,
    ReferrerProfile,
    ReferralRequest,
)
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    email_sender: EmailSender | None = None,
    redis_client: Any | None = None,
    check_redis_on_startup: bool = True,
    file_storage: PrivateFileStorage | None = None,
    malware_scanner: MalwareScanner | None = None,
    profile_fetcher: ProfileFetcher | None = None,
) -> FastAPI:
    app_settings = settings or Settings.from_env()
    owns_engine = session_factory is None
    if session_factory is None:
        engine = create_async_engine(
            app_settings.database_url,
            pool_pre_ping=True,
            connect_args={"ssl": postgres_ssl_context()}
            if app_settings.app_env == "production"
            else {},
        )
        factory = async_sessionmaker(
            engine, expire_on_commit=False, class_=AsyncSession
        )
    else:
        engine = None
        factory = session_factory
    owns_redis = redis_client is None
    redis = redis_client or Redis.from_url(
        app_settings.redis_url, decode_responses=True
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if check_redis_on_startup:
            await cast(Awaitable[bool], redis.ping())
        try:
            yield
        finally:
            if owns_redis:
                await redis.aclose()
            if owns_engine and engine is not None:
                await engine.dispose()

    app = FastAPI(
        title="ReferBridge API",
        description="Privacy-first employee referral platform",
        version="0.2.0",
        docs_url="/docs" if app_settings.app_env != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = app_settings
    app.state.session_factory = factory
    app.state.email_sender = email_sender or SMTPEmailSender(app_settings)
    app.state.redis = redis
    app.state.file_storage = (
        file_storage if file_storage is not None else S3PrivateFileStorage(app_settings)
    )
    app.state.malware_scanner = (
        malware_scanner
        if malware_scanner is not None
        else ClamAVScanner(app_settings.clamav_host, app_settings.clamav_port)
    )
    app.state.profile_fetcher = (
        profile_fetcher if profile_fetcher is not None else PublicProfileFetcher()
    )
    app.include_router(auth_router)
    app.include_router(onboarding_router)
    app.include_router(discovery_router)
    app.include_router(referrals_router)
    app.include_router(files_router)
    app.include_router(integrations_router)
    app.include_router(notifications_router)
    app.include_router(reports_router)
    app.include_router(moderation_router)

    @app.middleware("http")
    async def enforce_origin_and_security_headers(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if request.method == "POST" and request.url.path == "/api/v1/files/resume":
            content_length = request.headers.get("content-length")
            try:
                body_size = int(content_length) if content_length is not None else -1
            except ValueError:
                body_size = -1
            if body_size < 0:
                return JSONResponse(
                    status_code=411,
                    content={"detail": "A valid Content-Length header is required"},
                )
            if body_size > MAX_RESUME_BYTES + MAX_MULTIPART_OVERHEAD_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Resume exceeds the 10 MiB upload limit"},
                )
        origin = request.headers.get("origin")
        if (
            request.method in UNSAFE_METHODS
            and origin is not None
            and origin not in app_settings.allowed_origins
        ):
            return JSONResponse(
                status_code=403, content={"detail": "Request origin is not allowed"}
            )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=()"
        )
        if app_settings.secure_cookies:
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        if request.url.path.startswith(
            (
                "/api/v1/auth",
                "/api/v1/onboarding",
                "/api/v1/discovery",
                "/api/v1/referrals",
                "/api/v1/files",
                "/api/v1/candidate/integrations",
                "/api/v1/notifications",
                "/api/v1/reports",
                "/api/v1/moderation",
            )
        ):
            response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(app_settings.allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )

    @app.get("/api/v1/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/v1/health/ready", tags=["health"])
    async def readiness() -> JSONResponse:
        try:
            async with factory() as session:
                await session.execute(text("SELECT 1"))
            await cast(Awaitable[bool], redis.ping())
        except (SQLAlchemyError, RedisError, OSError):
            logger.exception("Readiness check failed")
            return JSONResponse(
                status_code=503,
                content={"status": "not_ready"},
            )
        return JSONResponse(content={"status": "ready"})

    return app


app = create_app()
