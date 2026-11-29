from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from starlette.middleware.base import RequestResponseEndpoint

from app.core.config import Settings
from app.db.base import Base
from app.modules.auth.email import EmailSender, SMTPEmailSender
from app.modules.auth.models import AuthSession, EmailToken, User
from app.modules.auth.router import router as auth_router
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
    Company,
    CompanyDomain,
    ReferrerProfile,
    ReferralRequest,
)
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def create_app(
    settings: Settings | None = None,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    email_sender: EmailSender | None = None,
    redis_client: Any | None = None,
    check_redis_on_startup: bool = True,
) -> FastAPI:
    app_settings = settings or Settings.from_env()
    owns_engine = session_factory is None
    if session_factory is None:
        engine = create_async_engine(app_settings.database_url, pool_pre_ping=True)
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
    app.include_router(auth_router)
    app.include_router(onboarding_router)
    app.include_router(discovery_router)
    app.include_router(referrals_router)

    @app.middleware("http")
    async def enforce_origin_and_security_headers(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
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
        if request.url.path.startswith(
            (
                "/api/v1/auth",
                "/api/v1/onboarding",
                "/api/v1/discovery",
                "/api/v1/referrals",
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

    return app


app = create_app()
