import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
)


def validate_password_strength(value: str) -> str:
    if not (
        re.search(r"[A-Z]", value)
        and re.search(r"[0-9]", value)
        and re.search(r"[^A-Za-z0-9\s]", value)
    ):
        raise ValueError(
            "Password must include an uppercase letter, a number, and "
            "a special character"
        )
    return value


Password = Annotated[
    str,
    StringConstraints(min_length=8, max_length=128),
    AfterValidator(validate_password_strength),
]
OtpCode = Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]


class AuthRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MessageResponse(BaseModel):
    message: str


class RegisterRequest(AuthRequest):
    email: EmailStr
    password: Password
    signup_role: Literal["candidate", "referrer"] = "candidate"
    terms_accepted: bool
    privacy_accepted: bool


class EmailRequest(AuthRequest):
    email: EmailStr


class VerifyEmailRequest(EmailRequest):
    code: OtpCode


class LoginRequest(AuthRequest):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class PasswordResetRequest(EmailRequest):
    pass


class PasswordResetConfirm(VerifyEmailRequest):
    new_password: Password


class SessionResponse(BaseModel):
    id: UUID
    created_at: datetime
    expires_at: datetime
    user_agent: str | None
    current: bool


class UserResponse(BaseModel):
    id: UUID
    email: EmailStr
    signup_role: Literal["candidate", "referrer"]
    email_verified_at: datetime
    terms_accepted_at: datetime
    privacy_accepted_at: datetime
    consent_version: str
    created_at: datetime
