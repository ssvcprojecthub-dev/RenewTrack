"""Validation rules on auth request bodies (US-01)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.auth import (
    LoginRequest,
    PasswordChangeRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    TokenResponse,
)

VALID = {
    "organization_name": "Acme Clinic",
    "name": "Asha",
    "email": "asha@example.com",
    "password": "Str0ng-enough",
}


def test_register_accepts_valid_body_and_defaults_timezone() -> None:
    req = RegisterRequest(**VALID)

    assert req.timezone == "UTC"
    assert req.email == "asha@example.com"


@pytest.mark.parametrize(
    "password",
    ["Abcdefghij1", "abcdefghij1!", "ABCDEFGHIJ!1", "Abcdefghij!"],
)
def test_register_accepts_passwords_with_three_character_classes(password: str) -> None:
    assert RegisterRequest(**{**VALID, "password": password}).password == password


@pytest.mark.parametrize("password", ["abcdefghijkl", "abcdefghij12", "ABCDEFGHIJ!!"])
def test_register_rejects_weak_passwords(password: str) -> None:
    with pytest.raises(ValidationError, match="at least 3 of"):
        RegisterRequest(**{**VALID, "password": password})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("password", "Sh0rt!"),
        ("organization_name", "A"),
        ("name", ""),
        ("email", "not-an-email"),
    ],
)
def test_register_rejects_invalid_fields(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(**{**VALID, field: value})


def test_register_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(**VALID, role="owner")


def test_login_strips_whitespace_and_limits_password_length() -> None:
    assert LoginRequest(email=" asha@example.com ", password="x").email == "asha@example.com"
    with pytest.raises(ValidationError):
        LoginRequest(email="asha@example.com", password="x" * 129)


def test_password_reset_bodies() -> None:
    assert PasswordResetRequest(email="asha@example.com").email == "asha@example.com"
    assert PasswordResetConfirm(token="t", new_password="Str0ng-enough").token == "t"
    with pytest.raises(ValidationError):
        PasswordResetConfirm(token="t", new_password="short")


def test_password_change_body_requires_strength_and_forbids_extras() -> None:
    req = PasswordChangeRequest(current_password="Old-Passw0rd", new_password="Str0ng-enough")
    assert req.new_password == "Str0ng-enough"
    with pytest.raises(ValidationError, match="at least 3 of"):
        PasswordChangeRequest(current_password="Old-Passw0rd", new_password="onlylowercase")
    with pytest.raises(ValidationError):
        PasswordChangeRequest(current_password="", new_password="Str0ng-enough")
    with pytest.raises(ValidationError):
        PasswordChangeRequest(
            current_password="Old-Passw0rd", new_password="Str0ng-enough", extra="x"
        )


def test_token_response_defaults_to_bearer() -> None:
    assert TokenResponse(access_token="abc", expires_in=900).token_type == "bearer"
