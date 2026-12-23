from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.common import Schema


def _check_password_strength(v: str) -> str:
    classes = sum(
        [
            any(c.islower() for c in v),
            any(c.isupper() for c in v),
            any(c.isdigit() for c in v),
            any(not c.isalnum() for c in v),
        ]
    )
    if classes < 3:
        raise ValueError("Use at least 3 of: lowercase, uppercase, digit, symbol")
    return v


class RegisterRequest(Schema):
    """US-01."""

    organization_name: str = Field(min_length=2, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    timezone: str = "UTC"

    @field_validator("password")
    @classmethod
    def _strength(cls, v: str) -> str:
        return _check_password_strength(v)


class RegisterResponse(BaseModel):
    """The account opens once the emailed link is used, so there is no session yet."""

    email: str


class EmailVerifyRequest(Schema):
    token: str = Field(min_length=1, max_length=200)


class EmailVerifyResend(Schema):
    email: EmailStr


class LoginRequest(Schema):
    email: EmailStr
    password: str = Field(max_length=128)


class AuthUserResponse(BaseModel):
    id: UUID
    email: str
    name: str
    role: str
    organization_id: UUID


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int
    role: str | None = None
    user: AuthUserResponse | None = None


class PasswordResetRequest(Schema):
    email: EmailStr


class PasswordResetConfirm(Schema):
    token: str
    new_password: str = Field(min_length=10, max_length=128)


class PasswordChangeRequest(Schema):
    """Authenticated password update verified against the user's current password hash."""

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _strength(cls, v: str) -> str:
        return _check_password_strength(v)


class InvitePreviewRequest(Schema):
    """US-03. The token is in the body, not the URL, so it stays out of access logs."""

    token: str = Field(min_length=1, max_length=200)


class InvitePreviewOut(BaseModel):
    organization_name: str
    email: str
    role: str


class InviteAcceptRequest(InvitePreviewRequest):
    name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=10, max_length=128)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Enter your name")
        return v.strip()

    @field_validator("password")
    @classmethod
    def _strength(cls, v: str) -> str:
        return _check_password_strength(v)
