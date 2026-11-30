from __future__ import annotations

import asyncio
import logging
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.rate_limit import (
    code_confirmation_rate_limit,
    login_rate_limit,
    password_reset_rate_limit,
    register_rate_limit,
    verification_rate_limit,
)
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    SESSION_TTL,
    hash_csrf_token,
    hash_password,
    hash_session_token,
    new_csrf_token,
    new_session_token,
    utc_now,
    verify_password,
)
from app.db.session import get_db
from app.modules.auth.dependencies import (
    CSRF_COOKIE,
    CSRF_COOKIE_PATH,
    SESSION_COOKIE,
    AuthenticatedSession,
    require_authenticated,
    require_csrf,
)
from app.modules.auth.email import EmailDeliveryError, EmailSender
from app.modules.auth.email_policy import is_company_email
from app.modules.auth.models import AuthSession, User
from app.modules.auth.privacy import build_data_export
from app.modules.auth.schemas import (
    EmailRequest,
    LoginRequest,
    MessageResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    SessionResponse,
    UserResponse,
    VerifyEmailRequest,
)
from app.modules.auth.service import consume_email_code, issue_email_code
from app.modules.files.models import CandidateResume
from app.modules.files.storage import PrivateFileStorage, StorageUnavailable
from app.modules.moderation.models import (
    record_audit_event,
)
from app.modules.onboarding.models import CandidateProfile

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
CONSENT_VERSION = "referbridge-v1"
AUTH_COOKIE_PATH = "/api/v1/auth"
SESSION_COOKIE_PATH = "/api/v1"
LEGACY_SESSION_COOKIE_PATH = AUTH_COOKIE_PATH
SESSION_CREATED = "If the account can be created, a verification code will be sent."
EMAIL_REQUESTED = "If the account is eligible, a code will be sent."
CODE_REJECTED = "The code is invalid, expired, or has already been used."


def settings_for(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def email_sender_for(request: Request) -> EmailSender:
    return cast(EmailSender, request.app.state.email_sender)


def set_session_cookies(
    response: Response, request: Request, raw_token: str, csrf_token: str
) -> None:
    settings = settings_for(request)
    response.delete_cookie(
        SESSION_COOKIE,
        path=LEGACY_SESSION_COOKIE_PATH,
        secure=settings.secure_cookies,
        httponly=True,
        samesite="lax",
    )
    response.set_cookie(
        SESSION_COOKIE,
        raw_token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path=SESSION_COOKIE_PATH,
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=False,
        secure=settings.secure_cookies,
        samesite="strict",
        path=CSRF_COOKIE_PATH,
    )


def clear_session_cookies(response: Response, request: Request) -> None:
    secure = settings_for(request).secure_cookies
    for path in (SESSION_COOKIE_PATH, LEGACY_SESSION_COOKIE_PATH):
        response.delete_cookie(
            SESSION_COOKIE,
            path=path,
            secure=secure,
            httponly=True,
            samesite="lax",
        )
    response.delete_cookie(
        CSRF_COOKIE,
        path=CSRF_COOKIE_PATH,
        secure=secure,
        httponly=False,
        samesite="strict",
    )


async def deliver_code(
    sender: EmailSender, email: str, purpose: str, code: str
) -> None:
    try:
        await sender.send_code(email, purpose, code)
    except EmailDeliveryError as exc:
        logger.exception("Authentication email delivery failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery is temporarily unavailable. Please retry.",
        ) from exc


def user_response(user: User) -> UserResponse:
    if user.email_verified_at is None:
        raise RuntimeError("Only verified users can receive an authenticated response")
    return UserResponse(
        id=user.id,
        email=user.email,
        signup_role=user.signup_role,
        email_verified_at=user.email_verified_at,
        terms_accepted_at=user.terms_accepted_at,
        privacy_accepted_at=user.privacy_accepted_at,
        consent_version=user.consent_version,
        created_at=user.created_at,
    )


@router.post(
    "/register",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=MessageResponse,
    dependencies=[register_rate_limit],
)
async def register(
    body: RegisterRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    if not body.terms_accepted or not body.privacy_accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Terms and privacy consent are required",
        )
    email = str(body.email).strip().lower()
    if body.signup_role == "referrer" and not is_company_email(email):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Referrers must sign up with a company-issued email address. "
                "Personal email providers are not accepted."
            ),
        )
    existing = await session.scalar(select(User.id).where(User.email == email))
    if existing is not None:
        return MessageResponse(message=SESSION_CREATED)

    now = utc_now()
    user = User(
        email=email,
        password_hash=await asyncio.to_thread(hash_password, body.password),
        signup_role=body.signup_role,
        terms_accepted_at=now,
        privacy_accepted_at=now,
        consent_version=CONSENT_VERSION,
    )
    session.add(user)
    await session.flush()
    code = await issue_email_code(
        session, user, "email_verification", settings_for(request)
    )
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return MessageResponse(message=SESSION_CREATED)
    await deliver_code(email_sender_for(request), email, "email_verification", code)
    return MessageResponse(message=SESSION_CREATED)


@router.post(
    "/email-verification/request",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=MessageResponse,
    dependencies=[verification_rate_limit],
)
async def request_email_verification(
    body: EmailRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    email = str(body.email).strip().lower()
    user = await session.scalar(select(User).where(User.email == email))
    if user is not None and user.email_verified_at is None:
        code = await issue_email_code(
            session, user, "email_verification", settings_for(request)
        )
        await session.commit()
        await deliver_code(email_sender_for(request), email, "email_verification", code)
    return MessageResponse(message=EMAIL_REQUESTED)


@router.post(
    "/email-verification/confirm",
    response_model=MessageResponse,
    dependencies=[code_confirmation_rate_limit],
)
async def confirm_email_verification(
    body: VerifyEmailRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    email = str(body.email).strip().lower()
    user = await session.scalar(select(User).where(User.email == email))
    if user is None or user.email_verified_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=CODE_REJECTED
        )
    if not await consume_email_code(
        session,
        user.id,
        "email_verification",
        body.code,
        settings_for(request),
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=CODE_REJECTED
        )
    user.email_verified_at = utc_now()
    await session.commit()
    return MessageResponse(message="Email verified. You can now sign in.")


@router.post(
    "/login",
    response_model=UserResponse,
    dependencies=[login_rate_limit],
)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> UserResponse:
    email = str(body.email).strip().lower()
    user = await session.scalar(select(User).where(User.email == email))
    password_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    password_valid = await asyncio.to_thread(
        verify_password, password_hash, body.password
    )
    if user is None or not password_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect",
        )
    if user.banned_at is not None and (
        user.ban_expires_at is None or user.ban_expires_at > utc_now()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect",
        )
    if user.email_verified_at is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verify your email address before signing in",
        )

    raw_token = new_session_token()
    csrf_token = new_csrf_token()
    now = utc_now()
    auth_session = AuthSession(
        user_id=user.id,
        token_hash=hash_session_token(raw_token),
        csrf_hash=hash_csrf_token(csrf_token),
        user_agent=request.headers.get("user-agent", "")[:512] or None,
        expires_at=now + SESSION_TTL,
    )
    session.add(auth_session)
    await session.commit()
    set_session_cookies(response, request, raw_token, csrf_token)
    return user_response(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db)],
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
) -> Response:
    authenticated.auth_session.revoked_at = utc_now()
    await session.commit()
    clear_session_cookies(response, request)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserResponse)
async def get_me(
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
) -> UserResponse:
    return user_response(authenticated.user)


@router.get("/data-export", tags=["privacy"])
async def export_account_data(
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> JSONResponse:
    export = await build_data_export(session, authenticated.user)
    await session.commit()
    return JSONResponse(
        content=jsonable_encoder(export),
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": (
                'attachment; filename="referbridge-data-export.json"'
            ),
        },
    )


@router.get("/sessions", response_model=list[SessionResponse])
async def list_sessions(
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> list[SessionResponse]:
    now = utc_now()
    sessions = (
        await session.scalars(
            select(AuthSession)
            .where(
                AuthSession.user_id == authenticated.user.id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
            )
            .order_by(AuthSession.created_at.desc())
        )
    ).all()
    return [
        SessionResponse(
            id=item.id,
            created_at=item.created_at,
            expires_at=item.expires_at,
            user_agent=item.user_agent,
            current=item.id == authenticated.auth_session.id,
        )
        for item in sessions
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(
    session_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
) -> Response:
    auth_session = await db.scalar(
        select(AuthSession).where(
            AuthSession.id == session_id,
            AuthSession.user_id == authenticated.user.id,
            AuthSession.revoked_at.is_(None),
        )
    )
    if auth_session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Session not found"
        )
    auth_session.revoked_at = utc_now()
    await db.commit()
    if session_id == authenticated.auth_session.id:
        clear_session_cookies(response, request)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post(
    "/password-reset/request",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=MessageResponse,
    dependencies=[password_reset_rate_limit],
)
async def request_password_reset(
    body: PasswordResetRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    email = str(body.email).strip().lower()
    user = await session.scalar(select(User).where(User.email == email))
    if user is not None:
        code = await issue_email_code(
            session, user, "password_reset", settings_for(request)
        )
        await session.commit()
        await deliver_code(email_sender_for(request), email, "password_reset", code)
    return MessageResponse(message=EMAIL_REQUESTED)


@router.post(
    "/password-reset/confirm",
    response_model=MessageResponse,
    dependencies=[code_confirmation_rate_limit],
)
async def confirm_password_reset(
    body: PasswordResetConfirm,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    email = str(body.email).strip().lower()
    user = await session.scalar(select(User).where(User.email == email))
    if user is None or not await consume_email_code(
        session,
        user.id,
        "password_reset",
        body.code,
        settings_for(request),
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=CODE_REJECTED
        )
    user.password_hash = await asyncio.to_thread(hash_password, body.new_password)
    await session.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=utc_now())
    )
    await session.commit()
    clear_session_cookies(response, request)
    return MessageResponse(message="Password updated. Sign in with your new password.")


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db)],
    authenticated: Annotated[AuthenticatedSession, Depends(require_csrf)],
) -> Response:
    if str(
        body.email
    ).strip().lower() != authenticated.user.email or not await asyncio.to_thread(
        verify_password, authenticated.user.password_hash, body.password
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account confirmation failed",
        )
    resume_key = await session.scalar(
        select(CandidateResume.storage_key)
        .join(
            CandidateProfile,
            CandidateResume.candidate_profile_id == CandidateProfile.id,
        )
        .where(CandidateProfile.user_id == authenticated.user.id)
    )
    if resume_key is not None:
        storage = cast(PrivateFileStorage, request.app.state.file_storage)
        try:
            await storage.delete(resume_key)
        except StorageUnavailable as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Private resume cleanup is unavailable; account deletion was "
                    "not completed"
                ),
            ) from exc
    await record_audit_event(
        session,
        actor_user_id=authenticated.user.id,
        event_type="account.deleted",
        entity_type="user",
        entity_id=authenticated.user.id,
    )
    await session.delete(authenticated.user)
    await session.commit()
    clear_session_cookies(response, request)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
