"""Auth endpoints (US-01, US-02). Thin router: validate → call service → set cookie."""

from __future__ import annotations

import ipaddress

from fastapi import APIRouter, Request, Response, status

from app.api.deps import Ctx, DbSession
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.schemas.auth import (
    EmailVerifyRequest,
    EmailVerifyResend,
    InviteAcceptRequest,
    InvitePreviewOut,
    InvitePreviewRequest,
    LoginRequest,
    PasswordChangeRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
)
from app.services import auth as auth_service
from app.services import invitations as invitation_service

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE_NAME = "rt_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.is_production_like,
        samesite="strict",
        path=REFRESH_COOKIE_PATH,
        max_age=settings.REFRESH_TOKEN_TTL_DAYS * 86400,
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        secure=settings.is_production_like,
        samesite="strict",
        path=REFRESH_COOKIE_PATH,
    )


def _client_ip(request: Request) -> str | None:
    if not request.client or not request.client.host:
        return None
    try:
        ipaddress.ip_address(request.client.host)
    except ValueError:
        return None
    return request.client.host


@router.post(
    "/register",
    response_model=RegisterResponse,
    summary="Register organization + owner, and email a confirmation link (US-01)",
    status_code=status.HTTP_201_CREATED,
)
def register(body: RegisterRequest, request: Request, session: DbSession) -> RegisterResponse:
    outcome = auth_service.register(session, body, ip=_client_ip(request))
    if outcome.error is not None:
        raise outcome.error
    return RegisterResponse(email=str(body.email).strip().lower())


@router.post(
    "/verify-email",
    summary="Confirm an email address with the emailed link (US-01)",
    status_code=status.HTTP_204_NO_CONTENT,
)
def verify_email(body: EmailVerifyRequest, request: Request, session: DbSession) -> None:
    auth_service.verify_email(session, body, ip=_client_ip(request))


@router.post(
    "/verify-email/resend",
    summary="Send the confirmation link again (US-01)",
    status_code=status.HTTP_204_NO_CONTENT,
)
def resend_verification(body: EmailVerifyResend, session: DbSession) -> None:
    auth_service.resend_verification(session, body)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Log in (US-02)",
)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: DbSession,
) -> TokenResponse:
    outcome = auth_service.login(session, body, ip=_client_ip(request))
    if outcome.error is not None:
        # Commit failed_login_count / locked_until before raising the HTTP error.
        session.commit()
        raise outcome.error
    if outcome.token_response is None or outcome.refresh_token is None:
        raise AppError(ErrorCode.INTERNAL_ERROR, "Authentication failed", status_code=500)
    _set_refresh_cookie(response, outcome.refresh_token)
    return outcome.token_response


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Rotate refresh token (US-02)",
)
def refresh(
    request: Request,
    response: Response,
    session: DbSession,
) -> TokenResponse:
    outcome = auth_service.refresh(session, request.cookies.get(REFRESH_COOKIE_NAME))
    if outcome.error is not None:
        # Commit family revocation (reuse detection) before returning 401.
        session.commit()
        _clear_refresh_cookie(response)
        raise outcome.error
    if outcome.token_response is None or outcome.refresh_token is None:
        raise AppError(ErrorCode.INTERNAL_ERROR, "Session refresh failed", status_code=500)
    _set_refresh_cookie(response, outcome.refresh_token)
    return outcome.token_response


@router.post(
    "/logout",
    summary="Log out (US-02)",
    status_code=status.HTTP_204_NO_CONTENT,
)
def logout(
    request: Request,
    session: DbSession,
) -> Response:
    auth_service.logout(session, request.cookies.get(REFRESH_COOKIE_NAME))
    resp = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(resp)
    return resp


@router.post(
    "/password-reset/request",
    summary="Request password reset (US-02)",
    status_code=status.HTTP_204_NO_CONTENT,
)
def password_reset_request(
    body: PasswordResetRequest,
    session: DbSession,
) -> None:
    auth_service.request_password_reset(session, body)


@router.post(
    "/password-reset/confirm",
    summary="Confirm password reset (US-02)",
    status_code=status.HTTP_204_NO_CONTENT,
)
def password_reset_confirm(
    body: PasswordResetConfirm,
    request: Request,
    session: DbSession,
) -> None:
    outcome = auth_service.confirm_password_reset(session, body, ip=_client_ip(request))
    if outcome.error is not None:
        raise outcome.error


@router.post(
    "/password/change",
    response_model=TokenResponse,
    summary="Change current user's password and rotate sessions (US-02)",
)
def change_password(
    body: PasswordChangeRequest,
    ctx: Ctx,
    response: Response,
) -> TokenResponse:
    outcome = auth_service.change_password(
        ctx.session,
        user_id=ctx.actor.user_id,
        organization_id=ctx.organization_id,
        membership_id=ctx.membership_id,
        body=body,
        ip=ctx.ip,
    )
    if outcome.error is not None:
        raise outcome.error
    if outcome.token_response is None or outcome.refresh_token is None:
        raise AppError(ErrorCode.INTERNAL_ERROR, "Password change failed", status_code=500)
    _set_refresh_cookie(response, outcome.refresh_token)
    return outcome.token_response


@router.post(
    "/invites/preview",
    response_model=InvitePreviewOut,
    summary="Who an invitation is from and for (US-03)",
)
def preview_invite(body: InvitePreviewRequest, session: DbSession) -> InvitePreviewOut:
    return invitation_service.preview(session, body.token)


@router.post(
    "/invites/accept",
    response_model=TokenResponse,
    summary="Accept an invitation: create the account and sign in (US-03)",
    status_code=status.HTTP_201_CREATED,
)
def accept_invite(
    body: InviteAcceptRequest,
    request: Request,
    response: Response,
    session: DbSession,
) -> TokenResponse:
    outcome = invitation_service.accept(session, body, ip=_client_ip(request))
    if outcome.token_response is None or outcome.refresh_token is None:
        raise AppError(ErrorCode.INTERNAL_ERROR, "Authentication failed", status_code=500)
    _set_refresh_cookie(response, outcome.refresh_token)
    return outcome.token_response
