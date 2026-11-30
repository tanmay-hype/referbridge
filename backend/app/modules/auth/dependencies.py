from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_csrf_token, hash_session_token, utc_now
from app.db.session import get_db
from app.modules.auth.models import AuthSession, User

SESSION_COOKIE = "rb_session"
CSRF_COOKIE = "rb_csrf"
CSRF_HEADER = "X-CSRF-Token"
CSRF_COOKIE_PATH = "/"


@dataclass(frozen=True)
class AuthenticatedSession:
    auth_session: AuthSession
    user: User


async def require_authenticated(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> AuthenticatedSession:
    raw_token = request.cookies.get(SESSION_COOKIE)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    auth_session = await session.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == hash_session_token(raw_token),
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > utc_now(),
        )
    )
    if auth_session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    user = await session.get(User, auth_session.user_id)
    if user is None or user.email_verified_at is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    if user.banned_at is not None and (
        user.ban_expires_at is None or user.ban_expires_at > utc_now()
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account access is restricted",
        )
    return AuthenticatedSession(auth_session=auth_session, user=user)


async def require_moderator(
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
) -> AuthenticatedSession:
    if not authenticated.user.is_moderator:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Moderator access required"
        )
    return authenticated


async def require_csrf(
    request: Request,
    authenticated: Annotated[AuthenticatedSession, Depends(require_authenticated)],
) -> AuthenticatedSession:
    cookie_token = request.cookies.get(CSRF_COOKIE, "")
    header_token = request.headers.get(CSRF_HEADER, "")
    if (
        not cookie_token
        or not header_token
        or not secrets.compare_digest(cookie_token, header_token)
        or not secrets.compare_digest(
            hash_csrf_token(cookie_token), authenticated.auth_session.csrf_hash
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token missing or invalid",
        )
    return authenticated
