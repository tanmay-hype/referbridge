from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.security import hash_csrf_token, hash_session_token
from app.db.base import Base
from app.main import create_app
from app.modules.auth.models import AuthSession, EmailToken, User
from app.modules.files.limits import MAX_RESUME_BYTES
from app.modules.files.scanner import ScannerUnavailable
from app.modules.files.storage import StorageUnavailable
from app.modules.integrations.models import CandidateIntegration
from app.modules.integrations.providers import (
    ProfileNotFound,
    ProfileProvider,
    ProfileProviderUnavailable,
    ProfileSnapshot,
)
from app.modules.moderation.models import AuditEvent
from app.modules.notifications.models import Notification
from app.modules.onboarding.models import ReferrerProfile
from app.workers.phase6 import run_once

TEST_PASSWORD = "StrongPass!2026"


class CapturingEmailSender:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str, str]] = []

    async def send_code(self, email: str, purpose: str, code: str) -> None:
        self.messages.append((email, purpose, code))

    async def send_notification(self, email: str, subject: str, body: str) -> None:
        self.messages.append((email, subject, body))

    def latest_code(self, purpose: str) -> str:
        return next(
            code
            for _, message_purpose, code in reversed(self.messages)
            if message_purpose == purpose
        )


class MemoryRateLimitRedis:
    def __init__(self) -> None:
        self.entries: dict[str, list[float]] = defaultdict(list)

    async def ping(self) -> bool:
        return True

    async def eval(
        self,
        _script: str,
        _key_count: int,
        key: str,
        window_ms: int,
        limit: int,
        _nonce: str,
    ) -> int:
        now = time.monotonic()
        window_seconds = window_ms / 1000
        self.entries[key] = [
            timestamp
            for timestamp in self.entries[key]
            if timestamp > now - window_seconds
        ]
        if len(self.entries[key]) >= limit:
            return 0
        self.entries[key].append(now)
        return 1


class MemoryPrivateFileStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    async def put(self, key: str, payload: bytes) -> None:
        self.objects[key] = payload

    async def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    async def presign_download(self, key: str) -> str:
        if key not in self.objects:
            raise StorageUnavailable
        return f"https://files.example.test/{key}?signature=test"


class MemoryMalwareScanner:
    def __init__(self) -> None:
        self.scanned: list[bytes] = []
        self.clean = True
        self.unavailable = False

    async def scan(self, payload: bytes) -> bool:
        self.scanned.append(payload)
        if self.unavailable:
            raise ScannerUnavailable
        return self.clean


@pytest.fixture
def auth_client(
    tmp_path: Path,
) -> Iterator[tuple[TestClient, CapturingEmailSender, Any]]:
    database_path = tmp_path / "auth.sqlite"
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")

    @event.listens_for(engine.sync_engine, "connect")
    def enable_sqlite_foreign_keys(connection: Any, _: Any) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async def create_tables() -> None:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    asyncio.run(create_tables())
    asyncio.run(engine.dispose())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    sender = CapturingEmailSender()
    app = create_app(
        Settings(
            app_env="test",
            app_secret_key="test-key-with-at-least-thirty-two-characters",
            database_url=f"sqlite+aiosqlite:///{database_path}",
            redis_url="redis://localhost:6379/0",
            smtp_host="localhost",
            smtp_port=1025,
            smtp_from="ReferBridge <test@example.test>",
            smtp_username=None,
            smtp_password=None,
            smtp_use_tls=False,
            allowed_origins=("http://localhost:3000",),
            file_storage_endpoint_url="http://object-storage:8333",
            file_storage_public_endpoint_url="http://localhost:9000",
            file_storage_access_key="test-storage-key",
            file_storage_secret_key="test-secret-key",
            file_storage_bucket="referbridge-test",
            clamav_host="localhost",
            clamav_port=3310,
        ),
        session_factory=factory,
        email_sender=sender,
        redis_client=MemoryRateLimitRedis(),
        check_redis_on_startup=False,
    )
    with TestClient(app) as client:
        yield client, sender, engine
    asyncio.run(engine.dispose())


def register(
    client: TestClient,
    email: str = "person@example.com",
    signup_role: str = "candidate",
) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": TEST_PASSWORD,
            "signup_role": signup_role,
            "terms_accepted": True,
            "privacy_accepted": True,
        },
    )
    assert response.status_code == 202


def verify_email(
    client: TestClient, sender: CapturingEmailSender, email: str = "person@example.com"
) -> None:
    response = client.post(
        "/api/v1/auth/email-verification/confirm",
        json={"email": email, "code": sender.latest_code("email_verification")},
    )
    assert response.status_code == 200


def login(
    client: TestClient,
    email: str = "person@example.com",
    password: str = TEST_PASSWORD,
) -> str:
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200
    assert "httponly" in response.headers["set-cookie"].lower()
    assert any(
        header.startswith("rb_csrf=") and "Path=/" in header
        for header in response.headers.get_list("set-cookie")
    )
    assert any(
        header.startswith("rb_session=") and "Path=/api/v1;" in header
        for header in response.headers.get_list("set-cookie")
    )
    return client.cookies["rb_csrf"]


def test_registration_verification_login_and_csrf_logout(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    client, sender, engine = auth_client
    register(client, "Person@Example.com")

    unverified_login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "person@example.com",
            "password": TEST_PASSWORD,
        },
    )
    assert unverified_login.status_code == 403
    verify_email(client, sender, "person@example.com")

    csrf_token = login(client)
    session_token = client.cookies["rb_session"]

    async def read_stored_hashes() -> tuple[str, str]:
        async with async_sessionmaker(engine)() as session:
            auth_session = await session.scalar(select(AuthSession))
            assert auth_session is not None
            return auth_session.token_hash, auth_session.csrf_hash

    stored_session_hash, stored_csrf_hash = asyncio.run(read_stored_hashes())
    assert stored_session_hash == hash_session_token(session_token)
    assert stored_session_hash != session_token
    assert stored_csrf_hash == hash_csrf_token(csrf_token)

    current = client.get("/api/v1/auth/me")
    assert current.status_code == 200
    assert current.json()["email"] == "person@example.com"
    assert current.json()["consent_version"] == "referbridge-v1"

    missing_csrf = client.post("/api/v1/auth/logout")
    assert missing_csrf.status_code == 403
    logout_response = client.post(
        "/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token}
    )
    assert logout_response.status_code == 204
    assert any(
        header.startswith("rb_session=") and "Path=/api/v1/auth;" in header
        for header in logout_response.headers.get_list("set-cookie")
    )
    assert any(
        header.startswith("rb_session=") and "Path=/api/v1;" in header
        for header in logout_response.headers.get_list("set-cookie")
    )
    assert client.get("/api/v1/auth/me").status_code == 401


def test_referrer_signup_requires_company_email_and_candidate_accepts_any_email(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    client, sender, _ = auth_client
    terms = {
        "password": TEST_PASSWORD,
        "terms_accepted": True,
        "privacy_accepted": True,
    }

    personal_referrer = client.post(
        "/api/v1/auth/register",
        json={
            **terms,
            "email": "referrer@gmail.com",
            "signup_role": "referrer",
        },
    )
    assert personal_referrer.status_code == 422
    assert "company-issued email" in personal_referrer.json()["detail"]

    register(client, "candidate@gmail.com")
    verify_email(client, sender, "candidate@gmail.com")
    candidate_csrf = login(client, "candidate@gmail.com")
    assert client.get("/api/v1/auth/me").json()["signup_role"] == "candidate"
    candidate_referrer_profile = client.put(
        "/api/v1/onboarding/referrer",
        headers={"X-CSRF-Token": candidate_csrf},
        json={
            "full_name": "Candidate Account",
            "job_title": "Engineer",
            "company_name": "Example Labs",
            "work_email": "candidate@example.com",
            "paused": False,
        },
    )
    assert candidate_referrer_profile.status_code == 422

    register(client, "employee@example.com", signup_role="referrer")
    verify_email(client, sender, "employee@example.com")
    referrer_csrf = login(client, "employee@example.com")
    assert client.get("/api/v1/auth/me").json()["signup_role"] == "referrer"
    referrer_candidate_profile = client.put(
        "/api/v1/onboarding/candidate",
        headers={"X-CSRF-Token": referrer_csrf},
        json={
            "full_name": "Referrer Account",
            "headline": "Engineer",
            "target_roles": [],
            "skills": [],
            "discovery_consent": False,
            "identity_reveal_consent": False,
        },
    )
    assert referrer_candidate_profile.status_code == 200


def test_registration_validates_email_and_password_policy(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    client, _, _ = auth_client
    terms = {"terms_accepted": True, "privacy_accepted": True}

    invalid_email_and_short_password = client.post(
        "/api/v1/auth/register",
        json={
            **terms,
            "email": "not-an-email",
            "password": "Aa1!abc",
        },
    )
    assert invalid_email_and_short_password.status_code == 422
    errors = invalid_email_and_short_password.json()["detail"]
    assert any(error["loc"][-1] == "email" for error in errors)
    assert any(error["loc"][-1] == "password" for error in errors)

    for password in ("aa1!bcde", "Aa!bcdeF", "Aa1 bcde"):
        invalid_password = client.post(
            "/api/v1/auth/register",
            json={
                **terms,
                "email": "person@example.com",
                "password": password,
            },
        )
        assert invalid_password.status_code == 422

    valid_eight_character_password = client.post(
        "/api/v1/auth/register",
        json={
            **terms,
            "email": "person@example.com",
            "password": "Aa1!bcde",
        },
    )
    assert valid_eight_character_password.status_code == 202


def test_duplicate_registration_and_unknown_reset_do_not_disclose_accounts(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    client, sender, _ = auth_client
    register(client)
    first_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "person@example.com",
            "password": TEST_PASSWORD,
            "terms_accepted": True,
            "privacy_accepted": True,
        },
    )
    assert first_response.status_code == 202
    assert len(sender.messages) == 1

    known_reset = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "person@example.com"},
    )
    unknown_reset = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "unknown@example.com"},
    )
    assert known_reset.status_code == unknown_reset.status_code == 202
    assert known_reset.json() == unknown_reset.json()
    assert len(sender.messages) == 2


def test_email_code_attempts_are_bounded_and_codes_are_single_use(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    client, sender, engine = auth_client
    register(client)
    real_code = sender.latest_code("email_verification")

    async def read_code_hash() -> str:
        async with async_sessionmaker(engine)() as session:
            token = await session.scalar(select(EmailToken))
            assert token is not None
            return token.code_hash

    assert asyncio.run(read_code_hash()) != real_code
    wrong_code = "111111" if real_code == "000000" else "000000"
    for _ in range(5):
        response = client.post(
            "/api/v1/auth/email-verification/confirm",
            json={"email": "person@example.com", "code": wrong_code},
        )
        assert response.status_code == 400
    expired_by_attempt_limit = client.post(
        "/api/v1/auth/email-verification/confirm",
        json={
            "email": "person@example.com",
            "code": sender.latest_code("email_verification"),
        },
    )
    assert expired_by_attempt_limit.status_code == 400


def test_password_reset_revokes_existing_sessions_and_updates_password(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    client, sender, _ = auth_client
    register(client)
    verify_email(client, sender)
    csrf_token = login(client)

    reset_requested = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "person@example.com"},
    )
    assert reset_requested.status_code == 202
    reset_code = sender.latest_code("password_reset")
    reset = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "person@example.com",
            "code": reset_code,
            "new_password": "SaferPass!2026",
        },
    )
    assert reset.status_code == 200
    assert "rb_session" not in client.cookies
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.post(
            "/api/v1/auth/login",
            json={
                "email": "person@example.com",
                "password": TEST_PASSWORD,
            },
        ).status_code
        == 401
    )

    login(client, password="SaferPass!2026")
    reused_code = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "person@example.com",
            "code": reset_code,
            "new_password": "AnotherPass!2026",
        },
    )
    assert reused_code.status_code == 400
    assert csrf_token


def test_sessions_are_owned_revocable_and_account_deletion_is_confirmed(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    client, sender, engine = auth_client
    register(client)
    verify_email(client, sender)
    login(client)
    first_session_id = client.get("/api/v1/auth/sessions").json()[0]["id"]
    login(client)
    sessions = client.get("/api/v1/auth/sessions").json()
    assert len(sessions) == 2
    assert sum(item["current"] for item in sessions) == 1
    primary_csrf = client.cookies["rb_csrf"]
    with TestClient(client.app) as other_client:
        register(other_client, "other@example.com")
        verify_email(other_client, sender, "other@example.com")
        other_csrf = login(other_client, "other@example.com")
        cross_account_revoke = other_client.delete(
            f"/api/v1/auth/sessions/{first_session_id}",
            headers={"X-CSRF-Token": other_csrf},
        )
        assert cross_account_revoke.status_code == 404

    revoked = client.delete(
        f"/api/v1/auth/sessions/{first_session_id}",
        headers={"X-CSRF-Token": primary_csrf},
    )
    assert revoked.status_code == 204
    assert len(client.get("/api/v1/auth/sessions").json()) == 1

    invalid_confirmation = client.request(
        "DELETE",
        "/api/v1/auth/me",
        headers={"X-CSRF-Token": client.cookies["rb_csrf"]},
        json={"email": "person@example.com", "password": "wrong password"},
    )
    assert invalid_confirmation.status_code == 400
    deleted = client.request(
        "DELETE",
        "/api/v1/auth/me",
        headers={"X-CSRF-Token": client.cookies["rb_csrf"]},
        json={
            "email": "person@example.com",
            "password": TEST_PASSWORD,
        },
    )
    assert deleted.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401

    async def count_deleted_account_records() -> tuple[int, int, int, list[str]]:
        async with async_sessionmaker(engine)() as session:
            return (
                len(
                    (
                        await session.scalars(
                            select(User).where(User.email == "person@example.com")
                        )
                    ).all()
                ),
                len(
                    (
                        await session.scalars(
                            select(AuthSession)
                            .join(User)
                            .where(User.email == "person@example.com")
                        )
                    ).all()
                ),
                len(
                    (
                        await session.scalars(
                            select(EmailToken)
                            .join(User)
                            .where(User.email == "person@example.com")
                        )
                    ).all()
                ),
                list((await session.scalars(select(User.email))).all()),
            )

    assert asyncio.run(count_deleted_account_records()) == (
        0,
        0,
        0,
        ["other@example.com"],
    )


def test_origin_and_rate_limit_guards(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    client, _, _ = auth_client
    body = {
        "email": "person@example.com",
        "password": TEST_PASSWORD,
        "terms_accepted": True,
        "privacy_accepted": True,
    }
    rejected_origin = client.post(
        "/api/v1/auth/register",
        json=body,
        headers={"Origin": "https://attacker.example"},
    )
    assert rejected_origin.status_code == 403

    for _ in range(5):
        assert client.post("/api/v1/auth/register", json=body).status_code == 202
    rate_limited = client.post("/api/v1/auth/register", json=body)
    assert rate_limited.status_code == 429
    assert rate_limited.headers["Retry-After"] == "3600"


def test_candidate_onboarding_tracks_completeness_and_consent(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    client, sender, _ = auth_client
    register(client)
    verify_email(client, sender)
    csrf_token = login(client)
    headers = {"X-CSRF-Token": csrf_token}

    empty_profile = client.get("/api/v1/onboarding")
    assert empty_profile.status_code == 200
    assert empty_profile.json() == {
        "signup_role": "candidate",
        "candidate": None,
        "referrer": None,
    }

    candidate_body = {
        "full_name": "Avery Candidate",
        "headline": "Backend engineer",
        "location": "Bengaluru",
        "years_experience": 4,
        "target_roles": ["Backend Engineer"],
        "skills": ["Python", "PostgreSQL"],
        "discovery_consent": True,
        "identity_reveal_consent": False,
    }
    missing_csrf = client.put("/api/v1/onboarding/candidate", json=candidate_body)
    assert missing_csrf.status_code == 403
    profile = client.put(
        "/api/v1/onboarding/candidate", headers=headers, json=candidate_body
    )
    assert profile.status_code == 200
    assert profile.json()["completeness"] == 100
    assert profile.json()["discovery_consent_at"] is not None
    assert profile.json()["identity_reveal_consent_at"] is None

    updated = client.put(
        "/api/v1/onboarding/candidate",
        headers=headers,
        json={
            "full_name": "Avery Candidate",
            "headline": "Backend engineer",
            "location": "",
            "years_experience": 4,
            "target_roles": [],
            "skills": [],
            "discovery_consent": False,
            "identity_reveal_consent": True,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["completeness"] == 50
    assert updated.json()["discovery_consent_at"] is None
    assert updated.json()["identity_reveal_consent_at"] is not None


def test_referrer_work_email_verification_quota_and_pause_mode(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    client, sender, _ = auth_client
    register(client, "riley@example.com", signup_role="referrer")
    verify_email(client, sender, "riley@example.com")
    csrf_token = login(client, "riley@example.com")
    headers = {"X-CSRF-Token": csrf_token}
    profile_body = {
        "full_name": "Riley Referrer",
        "job_title": "Staff Engineer",
        "company_name": "Example Labs",
        "work_email": "riley@example.com",
        "paused": False,
    }

    saved = client.put(
        "/api/v1/onboarding/referrer", headers=headers, json=profile_body
    )
    assert saved.status_code == 200
    assert saved.json()["can_accept_requests"] is False
    assert saved.json()["monthly_request_quota"] == 5

    requested = client.post(
        "/api/v1/onboarding/referrer/work-email/request", headers=headers
    )
    assert requested.status_code == 202
    code = sender.latest_code("referrer_work_email")
    wrong_code = "111111" if code != "111111" else "000000"
    invalid = client.post(
        "/api/v1/onboarding/referrer/work-email/confirm",
        headers=headers,
        json={"work_email": "riley@example.com", "code": wrong_code},
    )
    assert invalid.status_code == 400
    wrong_recipient = client.post(
        "/api/v1/onboarding/referrer/work-email/confirm",
        headers=headers,
        json={"work_email": "other@example.com", "code": code},
    )
    assert wrong_recipient.status_code == 400

    verified = client.post(
        "/api/v1/onboarding/referrer/work-email/confirm",
        headers=headers,
        json={"work_email": "riley@example.com", "code": code},
    )
    assert verified.status_code == 200
    assert verified.json()["work_email_verified_at"] is not None
    assert verified.json()["company_domain_verified"] is True
    assert verified.json()["can_accept_requests"] is True

    paused = client.put(
        "/api/v1/onboarding/referrer",
        headers=headers,
        json={**profile_body, "paused": True},
    )
    assert paused.status_code == 200
    assert paused.json()["paused"] is True
    assert paused.json()["can_accept_requests"] is False

    changed_email = client.put(
        "/api/v1/onboarding/referrer",
        headers=headers,
        json={**profile_body, "work_email": "riley@new.example.com"},
    )
    assert changed_email.status_code == 200
    assert changed_email.json()["work_email_verified_at"] is None
    assert changed_email.json()["company_domain_verified"] is False
    assert changed_email.json()["can_accept_requests"] is False


def set_up_verified_user(
    client: TestClient,
    sender: CapturingEmailSender,
    email: str,
    signup_role: str = "candidate",
) -> str:
    register(client, email, signup_role)
    verify_email(client, sender, email)
    return login(client, email)


def save_candidate_for_discovery(
    client: TestClient, csrf_token: str, name: str
) -> None:
    response = client.put(
        "/api/v1/onboarding/candidate",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "full_name": name,
            "headline": "Platform engineer",
            "location": "Bengaluru",
            "years_experience": 6,
            "target_roles": ["Platform Engineer"],
            "skills": ["Python", "PostgreSQL"],
            "discovery_consent": True,
            "identity_reveal_consent": False,
        },
    )
    assert response.status_code == 200


def create_verified_referrer(
    client: TestClient,
    sender: CapturingEmailSender,
    email: str,
    name: str,
    company: str,
) -> tuple[str, str]:
    csrf_token = set_up_verified_user(client, sender, email, "referrer")
    headers = {"X-CSRF-Token": csrf_token}
    profile = client.put(
        "/api/v1/onboarding/referrer",
        headers=headers,
        json={
            "full_name": name,
            "job_title": "Senior Engineer",
            "company_name": company,
            "work_email": email,
            "paused": False,
        },
    )
    assert profile.status_code == 200
    requested = client.post(
        "/api/v1/onboarding/referrer/work-email/request", headers=headers
    )
    assert requested.status_code == 202
    verified = client.post(
        "/api/v1/onboarding/referrer/work-email/confirm",
        headers=headers,
        json={
            "work_email": email,
            "code": sender.latest_code("referrer_work_email"),
        },
    )
    assert verified.status_code == 200
    return csrf_token, verified.json()["alias"]


def test_blind_discovery_request_state_machine_idor_and_quota(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    candidate_client, sender, engine = auth_client
    candidate_csrf = set_up_verified_user(
        candidate_client, sender, "candidate-one@example.com"
    )
    discovery_before_consent = candidate_client.get("/api/v1/discovery/referrers")
    assert discovery_before_consent.status_code == 409
    save_candidate_for_discovery(
        candidate_client, candidate_csrf, "Private Candidate One"
    )

    with TestClient(candidate_client.app) as referrer_client:
        referrer_csrf, referrer_alias = create_verified_referrer(
            referrer_client,
            sender,
            "referrer-one@example.com",
            "Private Referrer One",
            "Example Labs",
        )
        with TestClient(candidate_client.app) as second_referrer_client:
            second_referrer_csrf, second_referrer_alias = create_verified_referrer(
                second_referrer_client,
                sender,
                "referrer-two@example.com",
                "Private Referrer Two",
                "Other Labs",
            )
            assert second_referrer_alias != referrer_alias
            first_page = candidate_client.get("/api/v1/discovery/referrers?limit=1")
            assert first_page.status_code == 200
            first_result = first_page.json()
            assert len(first_result["items"]) == 1
            assert first_result["items"][0]["alias"] in {
                referrer_alias,
                second_referrer_alias,
            }
            assert first_result["next_cursor"]
            assert set(first_result["items"][0]) == {
                "alias",
                "job_title",
                "company_name",
            }
            assert "Private Referrer" not in first_page.text
            assert "referrer-one@example.com" not in first_page.text

            second_page = candidate_client.get(
                "/api/v1/discovery/referrers",
                params={"limit": 1, "cursor": first_result["next_cursor"]},
            )
            assert second_page.status_code == 200
            second_result = second_page.json()
            assert len(second_result["items"]) == 1
            assert (
                second_result["items"][0]["alias"] != first_result["items"][0]["alias"]
            )
            assert second_result["next_cursor"] is None
            tampered_cursor = first_result["next_cursor"][:-1] + (
                "A" if first_result["next_cursor"][-1] != "A" else "B"
            )
            tampered_cursor = (
                "A" if tampered_cursor[0] != "A" else "B"
            ) + tampered_cursor[1:]
            invalid_cursor = candidate_client.get(
                "/api/v1/discovery/referrers",
                params={"cursor": tampered_cursor},
            )
            assert invalid_cursor.status_code == 400
            company_filter = candidate_client.get(
                "/api/v1/discovery/referrers",
                params={"company": "example labs"},
            )
            assert company_filter.status_code == 200
            assert [item["alias"] for item in company_filter.json()["items"]] == [
                referrer_alias
            ]

            request_payload = {
                "referrer_alias": referrer_alias,
                "target_role": "Platform Engineer",
                "job_url": "https://jobs.example.com/platform",
                "message": (
                    "I am interested in the platform team and have relevant "
                    "production Python experience."
                ),
            }
            created = candidate_client.post(
                "/api/v1/referrals",
                headers={"X-CSRF-Token": candidate_csrf},
                json=request_payload,
            )
            assert created.status_code == 201
            referral_id = created.json()["id"]
            duplicate = candidate_client.post(
                "/api/v1/referrals",
                headers={"X-CSRF-Token": candidate_csrf},
                json=request_payload,
            )
            assert duplicate.status_code == 409

            initial_inbox = referrer_client.get("/api/v1/referrals/inbox")
            assert initial_inbox.status_code == 200
            inbox_item = initial_inbox.json()[0]
            assert inbox_item["candidate"]["alias"]
            assert "id" not in inbox_item["candidate"]
            assert inbox_item["candidate_name"] is None
            assert inbox_item["candidate_email"] is None
            assert "Private Candidate One" not in initial_inbox.text
            assert "candidate-one@example.com" not in initial_inbox.text

            with TestClient(candidate_client.app) as second_candidate:
                second_candidate_csrf = set_up_verified_user(
                    second_candidate, sender, "candidate-two@example.com"
                )
                save_candidate_for_discovery(
                    second_candidate,
                    second_candidate_csrf,
                    "Private Candidate Two",
                )
                foreign_withdraw = second_candidate.post(
                    f"/api/v1/referrals/{referral_id}/withdraw",
                    headers={"X-CSRF-Token": second_candidate_csrf},
                )
                assert foreign_withdraw.status_code == 404
                foreign_consent = second_candidate.post(
                    f"/api/v1/referrals/{referral_id}/identity-consent",
                    headers={"X-CSRF-Token": second_candidate_csrf},
                    json={"consent": True},
                )
                assert foreign_consent.status_code == 404

                with TestClient(candidate_client.app) as unrelated_referrer:
                    unrelated_csrf = set_up_verified_user(
                        unrelated_referrer,
                        sender,
                        "unrelated@example.com",
                    )
                    foreign_decision = unrelated_referrer.post(
                        f"/api/v1/referrals/{referral_id}/decision",
                        headers={"X-CSRF-Token": unrelated_csrf},
                        json={"decision": "accept"},
                    )
                    assert foreign_decision.status_code == 404

                referrer_profile = {
                    "full_name": "Private Referrer One",
                    "job_title": "Senior Engineer",
                    "company_name": "Example Labs",
                    "work_email": "referrer-one@example.com",
                }
                paused = referrer_client.put(
                    "/api/v1/onboarding/referrer",
                    headers={"X-CSRF-Token": referrer_csrf},
                    json={**referrer_profile, "paused": True},
                )
                assert paused.status_code == 200
                paused_accept = referrer_client.post(
                    f"/api/v1/referrals/{referral_id}/decision",
                    headers={"X-CSRF-Token": referrer_csrf},
                    json={"decision": "accept"},
                )
                assert paused_accept.status_code == 409
                resumed = referrer_client.put(
                    "/api/v1/onboarding/referrer",
                    headers={"X-CSRF-Token": referrer_csrf},
                    json={**referrer_profile, "paused": False},
                )
                assert resumed.status_code == 200
                accepted = referrer_client.post(
                    f"/api/v1/referrals/{referral_id}/decision",
                    headers={"X-CSRF-Token": referrer_csrf},
                    json={"decision": "accept"},
                )
                assert accepted.status_code == 200
                assert accepted.json()["state"] == "accepted"
                assert accepted.json()["candidate_name"] is None
                repeated_decision = referrer_client.post(
                    f"/api/v1/referrals/{referral_id}/decision",
                    headers={"X-CSRF-Token": referrer_csrf},
                    json={"decision": "decline"},
                )
                assert repeated_decision.status_code == 409

                consent = candidate_client.post(
                    f"/api/v1/referrals/{referral_id}/identity-consent",
                    headers={"X-CSRF-Token": candidate_csrf},
                    json={"consent": True},
                )
                assert consent.status_code == 200
                revealed_inbox = referrer_client.get("/api/v1/referrals/inbox")
                revealed = revealed_inbox.json()[0]
                assert revealed["candidate_name"] == "Private Candidate One"
                assert revealed["candidate_email"] == "candidate-one@example.com"

                second_request = candidate_client.post(
                    "/api/v1/referrals",
                    headers={"X-CSRF-Token": candidate_csrf},
                    json={
                        **request_payload,
                        "referrer_alias": second_referrer_alias,
                    },
                )
                assert second_request.status_code == 201
                withdrawn = candidate_client.post(
                    f"/api/v1/referrals/{second_request.json()['id']}/withdraw",
                    headers={"X-CSRF-Token": candidate_csrf},
                )
                assert withdrawn.status_code == 200
                assert withdrawn.json()["state"] == "withdrawn"
                declined_request = candidate_client.post(
                    "/api/v1/referrals",
                    headers={"X-CSRF-Token": candidate_csrf},
                    json={
                        **request_payload,
                        "referrer_alias": second_referrer_alias,
                    },
                )
                assert declined_request.status_code == 201
                declined = second_referrer_client.post(
                    f"/api/v1/referrals/{declined_request.json()['id']}/decision",
                    headers={"X-CSRF-Token": second_referrer_csrf},
                    json={"decision": "decline"},
                )
                assert declined.status_code == 200
                assert declined.json()["state"] == "declined"

                async def limit_referrer_quota() -> None:
                    async with async_sessionmaker(engine)() as session:
                        profile = await session.scalar(
                            select(ReferrerProfile)
                            .join(User, User.id == ReferrerProfile.user_id)
                            .where(User.email == "referrer-one@example.com")
                        )
                        assert profile is not None
                        profile.monthly_request_quota = 1
                        await session.commit()

                asyncio.run(limit_referrer_quota())
                over_quota = second_candidate.post(
                    "/api/v1/referrals",
                    headers={"X-CSRF-Token": second_candidate_csrf},
                    json=request_payload,
                )
                assert over_quota.status_code == 409


def test_private_resume_upload_sanitization_download_and_deletion(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    import pymupdf

    client, sender, _ = auth_client
    csrf_token = set_up_verified_user(client, sender, "resume-owner@example.com")
    save_candidate_for_discovery(client, csrf_token, "Resume Owner")
    storage = MemoryPrivateFileStorage()
    scanner = MemoryMalwareScanner()
    cast(FastAPI, client.app).state.file_storage = storage
    cast(FastAPI, client.app).state.malware_scanner = scanner
    headers = {"X-CSRF-Token": csrf_token}

    def pdf_with_metadata(title: str) -> bytes:
        document = pymupdf.open()  # type: ignore[no-untyped-call]
        page = document.new_page(width=612, height=792)
        page.insert_text((72, 72), "Private searchable resume text")
        document.set_metadata({"title": title, "author": "Private Candidate"})
        payload = cast(bytes, document.tobytes())  # type: ignore[no-untyped-call]
        document.close()  # type: ignore[no-untyped-call]
        return payload

    original = pdf_with_metadata("Private original title")
    wrong_type = client.post(
        "/api/v1/files/resume",
        headers=headers,
        files={"file": ("resume.txt", original, "text/plain")},
    )
    assert wrong_type.status_code == 415

    scanner.clean = False
    infected = client.post(
        "/api/v1/files/resume",
        headers=headers,
        files={"file": ("resume.pdf", original, "application/pdf")},
    )
    assert infected.status_code == 422
    assert not storage.objects
    scanner.clean = True

    invalid_pdf = client.post(
        "/api/v1/files/resume",
        headers=headers,
        files={
            "file": (
                "resume.pdf",
                b"%PDF-not a valid document",
                "application/pdf",
            )
        },
    )
    assert invalid_pdf.status_code == 422
    assert not storage.objects

    uploaded = client.post(
        "/api/v1/files/resume",
        headers=headers,
        files={"file": ("private-name.pdf", original, "application/pdf")},
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["file_name"] == "resume.pdf"
    assert "private-name" not in uploaded.text
    first_key = next(iter(storage.objects))
    sanitized = cast(
        Any,
        pymupdf.open(  # type: ignore[no-untyped-call]
            stream=storage.objects[first_key], filetype="pdf"
        ),
    )
    assert sanitized.page_count == 1
    assert sanitized[0].get_text() == ""
    assert len(sanitized[0].get_images()) == 1
    assert sanitized.metadata["title"] == ""
    assert sanitized.metadata["author"] == ""
    sanitized.close()
    assert scanner.scanned[-1] == storage.objects[first_key]

    download = client.get("/api/v1/files/resume/download-url")
    assert download.status_code == 200
    assert download.json()["expires_in"] == 300
    assert download.json()["url"].startswith("https://files.example.test/resumes/")

    with TestClient(client.app) as stranger:
        stranger_csrf = set_up_verified_user(
            stranger, sender, "resume-stranger@example.com"
        )
        assert stranger.get("/api/v1/files/resume").status_code == 409
        assert stranger.get("/api/v1/files/resume/download-url").status_code == 404
        assert (
            stranger.delete(
                "/api/v1/files/resume",
                headers={"X-CSRF-Token": stranger_csrf},
            ).status_code
            == 404
        )

    replacement = client.post(
        "/api/v1/files/resume",
        headers=headers,
        files={
            "file": (
                "replacement.pdf",
                pdf_with_metadata("Replacement title"),
                "application/pdf",
            )
        },
    )
    assert replacement.status_code == 201
    assert len(storage.objects) == 1
    assert first_key not in storage.objects
    deleted = client.delete("/api/v1/files/resume", headers=headers)
    assert deleted.status_code == 204
    assert not storage.objects


def test_account_deletion_removes_private_resume(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    import pymupdf

    client, sender, _ = auth_client
    email = "resume-deletion@example.com"
    csrf_token = set_up_verified_user(client, sender, email)
    save_candidate_for_discovery(client, csrf_token, "Resume Deletion")
    storage = MemoryPrivateFileStorage()
    cast(FastAPI, client.app).state.file_storage = storage
    cast(FastAPI, client.app).state.malware_scanner = MemoryMalwareScanner()

    document = pymupdf.open()  # type: ignore[no-untyped-call]
    document.new_page()
    pdf = cast(bytes, document.tobytes())  # type: ignore[no-untyped-call]
    document.close()  # type: ignore[no-untyped-call]
    uploaded = client.post(
        "/api/v1/files/resume",
        headers={"X-CSRF-Token": csrf_token},
        files={"file": ("resume.pdf", pdf, "application/pdf")},
    )
    assert uploaded.status_code == 201
    assert storage.objects

    deleted = client.request(
        "DELETE",
        "/api/v1/auth/me",
        headers={"X-CSRF-Token": csrf_token},
        json={"email": email, "password": TEST_PASSWORD},
    )
    assert deleted.status_code == 204
    assert not storage.objects
    assert client.get("/api/v1/auth/me").status_code == 401


def test_resume_upload_fails_closed_and_enforces_size_limit(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    import pymupdf

    client, sender, _ = auth_client
    csrf_token = set_up_verified_user(client, sender, "resume-limits@example.com")
    save_candidate_for_discovery(client, csrf_token, "Resume Limits")
    storage = MemoryPrivateFileStorage()
    scanner = MemoryMalwareScanner()
    scanner.unavailable = True
    cast(FastAPI, client.app).state.file_storage = storage
    cast(FastAPI, client.app).state.malware_scanner = scanner
    headers = {"X-CSRF-Token": csrf_token}

    document = pymupdf.open()  # type: ignore[no-untyped-call]
    document.new_page()
    pdf = cast(bytes, document.tobytes())  # type: ignore[no-untyped-call]
    document.close()  # type: ignore[no-untyped-call]
    scanner_down = client.post(
        "/api/v1/files/resume",
        headers=headers,
        files={"file": ("resume.pdf", pdf, "application/pdf")},
    )
    assert scanner_down.status_code == 503
    assert not storage.objects

    scanner.unavailable = False
    max_size_pdf = pdf.ljust(MAX_RESUME_BYTES, b" ")
    max_size_upload = client.post(
        "/api/v1/files/resume",
        headers=headers,
        files={
            "file": (
                "max-size.pdf",
                max_size_pdf,
                "application/pdf",
            )
        },
    )
    assert max_size_upload.status_code == 201
    assert len(storage.objects) == 1

    oversized = client.post(
        "/api/v1/files/resume",
        headers=headers,
        files={
            "file": (
                "oversized.pdf",
                b"%PDF-" + b"x" * (MAX_RESUME_BYTES + 1),
                "application/pdf",
            )
        },
    )
    assert oversized.status_code == 413
    assert len(storage.objects) == 1


def test_resume_sanitizer_rejects_excessive_embedded_image_pixels() -> None:
    import pymupdf

    from app.modules.files.sanitizer import InvalidResume, sanitize_resume

    document = pymupdf.open()  # type: ignore[no-untyped-call]
    page = document.new_page()
    image = pymupdf.Pixmap(  # type: ignore[no-untyped-call]
        pymupdf.csGRAY, pymupdf.IRect(0, 0, 5000, 5000), 0  # type: ignore[no-untyped-call]
    )
    image.clear_with(255)  # type: ignore[no-untyped-call]
    page.insert_image(page.rect, pixmap=image)  # type: ignore[no-untyped-call]
    payload = cast(bytes, document.tobytes(deflate=True))  # type: ignore[no-untyped-call]
    document.close()  # type: ignore[no-untyped-call]

    with pytest.raises(InvalidResume, match="safe image processing limit"):
        sanitize_resume(payload)


def test_candidate_profile_integrations_are_private_and_failure_safe(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    client, sender, engine = auth_client
    csrf_token = set_up_verified_user(
        client, sender, "profile-integrations@example.com"
    )
    headers = {"X-CSRF-Token": csrf_token}

    before_profile = client.get("/api/v1/candidate/integrations")
    assert before_profile.status_code == 409
    assert before_profile.headers["Cache-Control"] == "no-store"
    save_candidate_for_discovery(client, csrf_token, "Integration Candidate")

    class FakeProfileFetcher:
        def __init__(self) -> None:
            self.failure: Exception | None = None
            self.calls: list[tuple[ProfileProvider, str]] = []

        async def fetch(
            self, provider: ProfileProvider, username: str
        ) -> ProfileSnapshot:
            self.calls.append((provider, username))
            if self.failure is not None:
                raise self.failure
            return ProfileSnapshot(
                provider=provider,
                username=username,
                profile_url=f"https://github.com/{username}",
                public_repositories=12,
                followers=4,
            )

    fetcher = FakeProfileFetcher()
    cast(FastAPI, client.app).state.profile_fetcher = fetcher
    missing_csrf = client.put(
        "/api/v1/candidate/integrations/github",
        json={"username": "candidate"},
    )
    assert missing_csrf.status_code == 403

    invalid_username = client.put(
        "/api/v1/candidate/integrations/github",
        headers=headers,
        json={"username": "../other-host"},
    )
    assert invalid_username.status_code == 422
    assert fetcher.calls == []

    saved = client.put(
        "/api/v1/candidate/integrations/github",
        headers=headers,
        json={"username": "candidate"},
    )
    assert saved.status_code == 200
    assert saved.json()["profile_url"] == "https://github.com/candidate"
    assert saved.json()["public_repositories"] == 12
    assert "full_name" not in saved.json()

    fetcher.failure = ProfileProviderUnavailable()
    failed_refresh = client.put(
        "/api/v1/candidate/integrations/github",
        headers=headers,
        json={"username": "new-username"},
    )
    assert failed_refresh.status_code == 503
    assert "was not changed" in failed_refresh.json()["detail"]
    assert client.get("/api/v1/candidate/integrations").json()[0]["username"] == (
        "candidate"
    )

    fetcher.failure = ProfileNotFound()
    missing_provider_profile = client.put(
        "/api/v1/candidate/integrations/github",
        headers=headers,
        json={"username": "missing"},
    )
    assert missing_provider_profile.status_code == 404
    assert client.get("/api/v1/candidate/integrations").json()[0]["username"] == (
        "candidate"
    )

    with TestClient(client.app) as other_client:
        register(other_client, "other-integrations@example.com")
        verify_email(other_client, sender, "other-integrations@example.com")
        other_csrf = login(other_client, "other-integrations@example.com")
        save_candidate_for_discovery(other_client, other_csrf, "Other Candidate")
        assert other_client.get("/api/v1/candidate/integrations").json() == []
        assert (
            other_client.delete(
                "/api/v1/candidate/integrations/github",
                headers={"X-CSRF-Token": other_csrf},
            ).status_code
            == 404
        )

    removed = client.delete(
        "/api/v1/candidate/integrations/github",
        headers=headers,
    )
    assert removed.status_code == 204
    assert client.get("/api/v1/candidate/integrations").json() == []

    fetcher.failure = None
    reconnected = client.put(
        "/api/v1/candidate/integrations/github",
        headers=headers,
        json={"username": "candidate"},
    )
    assert reconnected.status_code == 200
    deleted = client.request(
        "DELETE",
        "/api/v1/auth/me",
        headers=headers,
        json={
            "email": "profile-integrations@example.com",
            "password": TEST_PASSWORD,
        },
    )
    assert deleted.status_code == 204

    async def count_integrations() -> int:
        async with async_sessionmaker(engine)() as session:
            return len((await session.scalars(select(CandidateIntegration))).all())

    assert asyncio.run(count_integrations()) == 0


def test_phase6_notifications_reports_moderation_audit_and_bans(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    candidate_client, sender, engine = auth_client
    candidate_csrf = set_up_verified_user(
        candidate_client, sender, "phase6-candidate@example.com"
    )
    save_candidate_for_discovery(
        candidate_client, candidate_csrf, "Phase Six Candidate"
    )

    with TestClient(candidate_client.app) as referrer_client:
        referrer_csrf, referrer_alias = create_verified_referrer(
            referrer_client,
            sender,
            "phase6-referrer@example.com",
            "Phase Six Referrer",
            "Example Labs",
        )
        referral = candidate_client.post(
            "/api/v1/referrals",
            headers={"X-CSRF-Token": candidate_csrf},
            json={
                "referrer_alias": referrer_alias,
                "target_role": "Platform Engineer",
                "message": (
                    "I have relevant experience and would appreciate your "
                    "consideration for this role."
                ),
            },
        )
        assert referral.status_code == 201
        referral_id = referral.json()["id"]

        referrer_notifications = referrer_client.get("/api/v1/notifications")
        assert referrer_notifications.status_code == 200
        notification = referrer_notifications.json()[0]
        assert notification["title"] == "New referral request"
        stream = referrer_client.get("/api/v1/notifications/stream")
        assert stream.status_code == 200
        assert stream.headers["content-type"].startswith("text/event-stream")
        assert f"id: {notification['id']}" in stream.text
        assert "event: notification" in stream.text
        assert notification["title"] in stream.text
        assert (
            candidate_client.post(
                f"/api/v1/notifications/{notification['id']}/read",
                headers={"X-CSRF-Token": candidate_csrf},
            ).status_code
            == 404
        )

        report = candidate_client.post(
            "/api/v1/reports",
            headers={"X-CSRF-Token": candidate_csrf},
            json={
                "referral_id": referral_id,
                "reason": "privacy",
                "details": "The other participant shared private information.",
            },
        )
        assert report.status_code == 201
        assert report.json()["status"] == "open"
        assert (
            candidate_client.post(
                "/api/v1/reports",
                headers={"X-CSRF-Token": candidate_csrf},
                json={
                    "referral_id": referral_id,
                    "reason": "privacy",
                    "details": "The other participant shared private information.",
                },
            ).status_code
            == 409
        )

        with TestClient(candidate_client.app) as moderator_client:
            moderator_csrf = set_up_verified_user(
                moderator_client, sender, "phase6-moderator@example.com"
            )
            assert moderator_client.get("/api/v1/moderation/reports").status_code == 403

            async def promote_moderator() -> None:
                async with async_sessionmaker(engine)() as session:
                    user = await session.scalar(
                        select(User).where(User.email == "phase6-moderator@example.com")
                    )
                    assert user is not None
                    user.is_moderator = True
                    await session.commit()

            asyncio.run(promote_moderator())
            queue = moderator_client.get("/api/v1/moderation/reports")
            assert queue.status_code == 200
            assert len(queue.json()) == 1
            decision = moderator_client.post(
                f"/api/v1/moderation/reports/{report.json()['id']}/decision",
                headers={"X-CSRF-Token": moderator_csrf},
                json={"decision": "resolve"},
            )
            assert decision.status_code == 200
            assert decision.json()["status"] == "resolved"

            events = moderator_client.get("/api/v1/moderation/audit")
            assert events.status_code == 200
            events_by_type = {event["event_type"]: event for event in events.json()}
            assert {
                "referral.created",
                "report.created",
                "report.resolved",
            }.issubset(events_by_type)
            assert events_by_type["referral.created"]["entity_id"] == referral_id
            assert events_by_type["report.created"]["entity_id"] == report.json()["id"]
            assert moderator_client.get("/api/v1/moderation/metrics").status_code == 200

            async def candidate_user_id() -> str:
                async with async_sessionmaker(engine)() as session:
                    user = await session.scalar(
                        select(User).where(User.email == "phase6-candidate@example.com")
                    )
                    assert user is not None
                    return str(user.id)

            target_id = asyncio.run(candidate_user_id())
            banned = moderator_client.post(
                f"/api/v1/moderation/users/{target_id}/ban",
                headers={"X-CSRF-Token": moderator_csrf},
                json={"reason": "Repeated abuse reports."},
            )
            assert banned.status_code == 204
            assert candidate_client.get("/api/v1/auth/me").status_code == 401
            unbanned = moderator_client.post(
                f"/api/v1/moderation/users/{target_id}/unban",
                headers={"X-CSRF-Token": moderator_csrf},
            )
            assert unbanned.status_code == 204
            login(candidate_client, "phase6-candidate@example.com")
            assert candidate_client.get("/api/v1/auth/me").status_code == 200

        async def deliver_queued_email() -> None:
            async with async_sessionmaker(engine)() as session:
                candidate = await session.scalar(
                    select(User).where(User.email == "phase6-candidate@example.com")
                )
                assert candidate is not None
                session.add(
                    Notification(
                        user_id=candidate.id,
                        kind="test.expired",
                        title="Expired notification",
                        message="This notification should be removed.",
                        expires_at=datetime.now(UTC) - timedelta(days=1),
                    )
                )
                await session.commit()
            await run_once(async_sessionmaker(engine), sender)

        asyncio.run(deliver_queued_email())
        assert any(
            subject == "New referral request" for _, subject, _ in sender.messages
        )

        async def check_notification_delivery_and_expiry() -> tuple[bool, int]:
            async with async_sessionmaker(engine)() as session:
                notification = await session.scalar(
                    select(Notification).where(
                        Notification.title == "New referral request"
                    )
                )
                expired_count = await session.scalar(
                    select(func.count(Notification.id)).where(
                        Notification.title == "Expired notification"
                    )
                )
                return (
                    notification is not None and notification.email_sent_at is not None,
                    expired_count or 0,
                )

        delivered, expired_count = asyncio.run(check_notification_delivery_and_expiry())
        assert delivered
        assert expired_count == 0
        assert (
            referrer_client.post(
                f"/api/v1/notifications/{notification['id']}/read",
                headers={"X-CSRF-Token": referrer_csrf},
            ).status_code
            == 204
        )


def test_account_data_export_is_private_and_uses_an_explicit_allowlist(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    client, sender, engine = auth_client
    csrf_token = set_up_verified_user(client, sender, "export@example.com")
    save_candidate_for_discovery(client, csrf_token, "Export Candidate")

    response = client.get("/api/v1/auth/data-export")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert "attachment" in response.headers["content-disposition"]
    exported = response.json()
    assert exported["export_version"] == 1
    assert exported["account"]["email"] == "export@example.com"
    assert exported["candidate_profile"]["full_name"] == "Export Candidate"
    assert exported["referrer_profile"] is None
    assert exported["resume_metadata"] is None
    assert exported["integrations"] == []
    assert "password_hash" not in response.text
    assert "storage_key" not in response.text

    async def export_event_exists() -> bool:
        async with async_sessionmaker(engine)() as session:
            return (
                await session.scalar(
                    select(AuditEvent.id).where(
                        AuditEvent.event_type == "account.data_exported"
                    )
                )
            ) is not None

    assert asyncio.run(export_event_exists())


def test_readiness_checks_database_cache_and_security_headers(
    auth_client: tuple[TestClient, CapturingEmailSender, Any],
) -> None:
    client, _, _ = auth_client
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["permissions-policy"] == (
        "camera=(), microphone=(), geolocation=()"
    )
