"""Authentication use cases: register, login, refresh rotation, logout, password reset."""

from __future__ import annotations

import contextlib
import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfoNotFoundError

import redis
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.core.clock import Clock, normalize_timezone, system_clock
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    needs_rehash,
    verify_password,
)
from app.db.session import bind_tenant
from app.integrations.email import (
    OutgoingEmail,
    PermanentEmailError,
    TransientEmailError,
    get_email_sender,
)
from app.models import Membership, Organization, User
from app.repositories import auth as auth_repo
from app.schemas.auth import (
    AuthUserResponse,
    EmailVerifyRequest,
    EmailVerifyResend,
    LoginRequest,
    PasswordChangeRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    TokenResponse,
)
from app.services import audit
from app.services.mail import link_email, send_or_fail

_DUMMY_PASSWORD_HASH = hash_password("dummy-timing-equalizer-password-123!")
_RESET_KEY_PREFIX = "pwd_reset:"
_VERIFY_KEY_PREFIX = "email_verify:"
_RATE_LIMIT_PREFIX = "auth_rl:"
_LOGIN_RATE_LIMIT_PER_IP = 30
_LOGIN_RATE_LIMIT_WINDOW_SECONDS = 60
_RESET_RATE_LIMIT_PER_EMAIL = 5
_RESET_RATE_LIMIT_WINDOW_SECONDS = 300
_VERIFY_RATE_LIMIT_PER_EMAIL = 5
_VERIFY_RATE_LIMIT_WINDOW_SECONDS = 300
_CHANGE_KEY_PREFIX = "pwd_change:"


@dataclass(frozen=True, slots=True)
class AuthOutcome:
    """Returned instead of raising so lockout and revocation updates commit cleanly."""

    token_response: TokenResponse | None = None
    refresh_token: str | None = None
    error: AppError | None = None


def _redis_client() -> redis.Redis:
    return redis.from_url(get_settings().REDIS_URL, decode_responses=True)


def _check_rate_limit(key: str, *, limit: int, window_seconds: int) -> bool:
    """Return True if request is within the limit, False if throttled."""
    try:
        client = _redis_client()
        full_key = f"{_RATE_LIMIT_PREFIX}{key}"
        count = int(client.incr(full_key))
        if count == 1:
            client.expire(full_key, window_seconds)
        return count <= limit
    except RedisError:
        return True


def issue_session(
    session: Session,
    *,
    user: User,
    membership: Membership,
    now: datetime,
    family_id: UUID | None = None,
) -> tuple[TokenResponse, str]:
    settings = get_settings()
    raw_refresh, refresh_hash = generate_opaque_token()
    auth_repo.create_refresh_token(
        session,
        user_id=user.id,
        membership_id=membership.id,
        family_id=family_id or uuid4(),
        token_hash=refresh_hash,
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_TTL_DAYS),
    )
    access_token = create_access_token(
        user_id=user.id,
        org_id=membership.organization_id,
        membership_id=membership.id,
        role=membership.role,
    )
    token_response = TokenResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_TTL_MINUTES * 60,
        role=membership.role,
        user=AuthUserResponse(
            id=user.id,
            email=user.email,
            name=user.name,
            role=membership.role,
            organization_id=membership.organization_id,
        ),
    )
    return token_response, raw_refresh


def _invalid_credentials() -> AppError:
    return AppError(
        ErrorCode.AUTH_INVALID_CREDENTIALS,
        "Invalid email or password",
        status_code=401,
    )


def register(
    session: Session,
    body: RegisterRequest,
    *,
    ip: str | None = None,
) -> AuthOutcome:
    email = str(body.email).strip().lower()
    if body.password.lower() == email:
        return AuthOutcome(
            error=AppError(
                ErrorCode.VALIDATION_ERROR,
                "Password cannot match your email address",
                status_code=422,
            )
        )
    try:
        timezone = normalize_timezone(body.timezone)
    except ZoneInfoNotFoundError:
        return AuthOutcome(
            error=AppError(
                ErrorCode.VALIDATION_ERROR,
                "Invalid timezone identifier",
                status_code=422,
            )
        )

    existing = auth_repo.get_user_by_email(session, email)
    if existing is not None and existing.status != "pending":
        return AuthOutcome(
            error=AppError(
                ErrorCode.CONFLICT_DUPLICATE_EMAIL,
                "An account with this email already exists",
                status_code=409,
            )
        )
    if not _may_send_verification(email):
        return AuthOutcome(
            error=AppError(
                ErrorCode.RATE_LIMITED,
                "Too many attempts for this email address. Wait a few minutes and try again.",
                status_code=429,
            )
        )

    name, organization_name = body.name.strip(), body.organization_name.strip()
    # Nobody has proved they own a pending address yet, so signing up again starts over.
    # Otherwise anyone could block an address by registering it first.
    membership = auth_repo.find_active_membership_for_user(existing.id) if existing else None
    org = session.get(Organization, membership.organization_id) if membership else None
    if existing is not None and org is not None:
        user = existing
        user.name, user.password_hash = name, hash_password(body.password)
        user.failed_login_count, user.locked_until = 0, None
        org.name, org.default_timezone = organization_name, timezone
        bind_tenant(session, org.id)
    else:
        org = auth_repo.create_organization(
            session, name=organization_name, default_timezone=timezone
        )
        user = auth_repo.create_user(
            session,
            email=email,
            name=name,
            password_hash=hash_password(body.password),
            status="pending",
            email_verified_at=None,
        )
        bind_tenant(session, org.id)
        auth_repo.create_membership(
            session, organization_id=org.id, user_id=user.id, role="owner", status="active"
        )
    audit.record(
        session,
        organization_id=org.id,
        actor_user_id=user.id,
        action="auth.registered",
        entity_type="user",
        entity_id=user.id,
        changes={"role": "owner"},
        ip=ip,
    )
    session.flush()
    _send_verification(user)
    return AuthOutcome()


def _may_send_verification(email: str) -> bool:
    return _check_rate_limit(
        f"verify:email:{hash_opaque_token(email)}",
        limit=_VERIFY_RATE_LIMIT_PER_EMAIL,
        window_seconds=_VERIFY_RATE_LIMIT_WINDOW_SECONDS,
    )


def _send_verification(user: User) -> None:
    """Email a confirmation link. One key per user, so a new link replaces the previous one."""
    settings = get_settings()
    raw, token_hash = generate_opaque_token()
    hours = settings.EMAIL_VERIFY_TTL_HOURS
    try:
        _redis_client().set(f"{_VERIFY_KEY_PREFIX}{user.id}", token_hash, ex=hours * 3600)
    except RedisError as exc:
        raise AppError(
            ErrorCode.INTERNAL_ERROR,
            "The email could not be sent. Try again in a few minutes.",
            status_code=503,
        ) from exc
    send_or_fail(
        link_email(
            to=user.email,
            subject="Confirm your email for RenewTrack",
            intro=["Confirm that this is your email address to start using RenewTrack."],
            button="Confirm email",
            url=f"{settings.FRONTEND_URL.rstrip('/')}/verify-email?token={user.id}.{raw}",
            footer=[
                f"This link works once and expires in {hours} hours.",
                "If you did not sign up for RenewTrack, you can safely ignore this email.",
            ],
        )
    )


def resend_verification(session: Session, body: EmailVerifyResend) -> None:
    """Never says whether the account exists, is already confirmed, or was throttled."""
    email = str(body.email).strip().lower()
    if not _may_send_verification(email):
        return
    user = auth_repo.get_user_by_email(session, email)
    if user is None or user.status != "pending":
        return
    with contextlib.suppress(AppError):
        _send_verification(user)


def verify_email(
    session: Session,
    body: EmailVerifyRequest,
    *,
    ip: str | None = None,
    clock: Clock = system_clock,
) -> None:
    expired = AppError(
        ErrorCode.AUTH_TOKEN_EXPIRED,
        "This link is invalid or has expired. If you already confirmed your email, sign in.",
        status_code=400,
    )
    raw_id, _, raw = body.token.partition(".")
    try:
        user_id = UUID(raw_id)
    except ValueError:
        raise expired from None
    key = f"{_VERIFY_KEY_PREFIX}{user_id}"
    try:
        redis_client = _redis_client()
        stored = redis_client.get(key)
        if not stored or not hmac.compare_digest(str(stored), hash_opaque_token(raw)):
            raise expired
        redis_client.delete(key)
    except RedisError:
        raise expired from None

    user = auth_repo.get_user_by_id(session, user_id)
    membership = auth_repo.find_active_membership_for_user(user_id)
    if user is None or user.status != "pending" or membership is None:
        raise expired
    user.status = "active"
    user.email_verified_at = clock.now_utc()
    bind_tenant(session, membership.organization_id)
    audit.record(
        session,
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        action="auth.email_verified",
        entity_type="user",
        entity_id=user.id,
        ip=ip,
    )


def login(
    session: Session,
    body: LoginRequest,
    *,
    ip: str | None = None,
    clock: Clock = system_clock,
) -> AuthOutcome:
    if ip and not _check_rate_limit(
        f"login:ip:{ip}",
        limit=_LOGIN_RATE_LIMIT_PER_IP,
        window_seconds=_LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    ):
        return AuthOutcome(
            error=AppError(
                ErrorCode.RATE_LIMITED,
                "Too many sign-in attempts. Please wait a moment and try again.",
                status_code=429,
            )
        )

    settings = get_settings()
    now = clock.now_utc()
    email = str(body.email).strip().lower()
    user = auth_repo.get_user_by_email(session, email)

    if user is None:
        # Equalize timing so callers cannot enumerate valid email addresses.
        verify_password(body.password, _DUMMY_PASSWORD_HASH)
        return AuthOutcome(error=_invalid_credentials())

    if user.locked_until is not None:
        locked_until = (
            user.locked_until
            if user.locked_until.tzinfo is not None
            else user.locked_until.replace(tzinfo=UTC)
        )
        if locked_until > now:
            return AuthOutcome(
                error=AppError(
                    ErrorCode.AUTH_ACCOUNT_LOCKED,
                    "Account is temporarily locked after too many failed sign-in attempts.",
                    status_code=423,
                )
            )
        user.locked_until = None
        user.failed_login_count = 0

    if user.status == "deactivated":
        verify_password(body.password, _DUMMY_PASSWORD_HASH)
        return AuthOutcome(error=_invalid_credentials())

    if not verify_password(body.password, user.password_hash):
        user.failed_login_count += 1
        if user.failed_login_count >= settings.LOGIN_MAX_FAILURES:
            user.locked_until = now + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
            membership = auth_repo.find_active_membership_for_user(user.id)
            if membership is not None:
                bind_tenant(session, membership.organization_id)
                audit.record(
                    session,
                    organization_id=membership.organization_id,
                    actor_user_id=None,  # nobody proved who they are
                    action="auth.locked",
                    entity_type="user",
                    entity_id=user.id,
                    ip=ip,
                )
            return AuthOutcome(
                error=AppError(
                    ErrorCode.AUTH_ACCOUNT_LOCKED,
                    "Account is temporarily locked after too many failed sign-in attempts.",
                    status_code=423,
                )
            )
        return AuthOutcome(error=_invalid_credentials())

    # After the password check, so strangers cannot learn which addresses have accounts.
    if user.status == "pending":
        return AuthOutcome(
            error=AppError(
                ErrorCode.AUTH_EMAIL_NOT_VERIFIED,
                "Please verify your email address before signing in.",
                status_code=403,
            )
        )

    membership = auth_repo.find_active_membership_for_user(user.id)
    if membership is None:
        return AuthOutcome(error=_invalid_credentials())

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)

    bind_tenant(session, membership.organization_id)
    audit.record(
        session,
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        ip=ip,
    )
    token_response, raw_refresh = issue_session(session, user=user, membership=membership, now=now)
    return AuthOutcome(token_response=token_response, refresh_token=raw_refresh)


def refresh(
    session: Session,
    raw_refresh_token: str | None,
    *,
    clock: Clock = system_clock,
) -> AuthOutcome:
    expired = AppError(ErrorCode.AUTH_TOKEN_EXPIRED, "Session expired", status_code=401)
    if not raw_refresh_token:
        return AuthOutcome(error=expired)

    now = clock.now_utc()
    row = auth_repo.get_refresh_token_by_hash(session, hash_opaque_token(raw_refresh_token))
    if row is None or row.revoked_at is not None:
        return AuthOutcome(error=expired)

    expires_at = (
        row.expires_at if row.expires_at.tzinfo is not None else row.expires_at.replace(tzinfo=UTC)
    )
    if expires_at <= now:
        row.revoked_at = now
        return AuthOutcome(error=expired)

    # Reuse detection (ADR-0006): presenting an already-rotated token revokes the whole family.
    if row.used_at is not None:
        auth_repo.revoke_refresh_family(session, family_id=row.family_id, revoked_at=now)
        return AuthOutcome(error=expired)

    user = auth_repo.get_user_by_id(session, row.user_id)
    membership = auth_repo.get_membership_by_id(row.membership_id)
    if (
        user is None
        or user.status != "active"
        or membership is None
        or membership.status != "active"
    ):
        auth_repo.revoke_refresh_family(session, family_id=row.family_id, revoked_at=now)
        return AuthOutcome(error=expired)

    row.used_at = now
    token_response, new_refresh = issue_session(
        session,
        user=user,
        membership=membership,
        now=now,
        family_id=row.family_id,
    )
    return AuthOutcome(token_response=token_response, refresh_token=new_refresh)


def logout(
    session: Session,
    raw_refresh_token: str | None,
    *,
    clock: Clock = system_clock,
) -> None:
    if not raw_refresh_token:
        return
    row = auth_repo.get_refresh_token_by_hash(session, hash_opaque_token(raw_refresh_token))
    if row is not None:
        auth_repo.revoke_refresh_family(
            session,
            family_id=row.family_id,
            revoked_at=clock.now_utc(),
        )


def request_password_reset(
    session: Session,
    body: PasswordResetRequest,
) -> None:
    """Never says whether the account exists, was throttled, or could not be emailed."""
    settings = get_settings()
    email = str(body.email).strip().lower()
    if not _check_rate_limit(
        f"reset:email:{hash_opaque_token(email)}",
        limit=_RESET_RATE_LIMIT_PER_EMAIL,
        window_seconds=_RESET_RATE_LIMIT_WINDOW_SECONDS,
    ):
        return

    user = auth_repo.get_user_by_email(session, email)
    if user is None or user.status != "active":
        return

    raw_token, token_hash = generate_opaque_token()
    try:
        # One key per user, so a new link replaces the previous one.
        _redis_client().set(
            f"{_RESET_KEY_PREFIX}{user.id}",
            token_hash,
            ex=settings.PASSWORD_RESET_TTL_MINUTES * 60,
        )
    except RedisError:
        return

    reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={user.id}.{raw_token}"
    with contextlib.suppress(TransientEmailError, PermanentEmailError):
        get_email_sender().send(
            OutgoingEmail(
                to=user.email,
                subject="Reset your RenewTrack password",
                text=(
                    f"Hi {user.name},\n\n"
                    "We received a request to reset your RenewTrack password.\n"
                    f"Use this single-use link within {settings.PASSWORD_RESET_TTL_MINUTES} "
                    f"minutes:\n{reset_url}\n\n"
                    "If you did not request this, you can safely ignore this email.\n"
                ),
            )
        )


def confirm_password_reset(
    session: Session,
    body: PasswordResetConfirm,
    *,
    ip: str | None = None,
    clock: Clock = system_clock,
) -> AuthOutcome:
    expired = AppError(
        ErrorCode.AUTH_TOKEN_EXPIRED,
        "This password reset link is invalid or has expired.",
        status_code=400,
    )
    classes = sum(
        [
            any(c.islower() for c in body.new_password),
            any(c.isupper() for c in body.new_password),
            any(c.isdigit() for c in body.new_password),
            any(not c.isalnum() for c in body.new_password),
        ]
    )
    if classes < 3:
        return AuthOutcome(
            error=AppError(
                ErrorCode.VALIDATION_ERROR,
                "Use at least 3 of: lowercase, uppercase, digit, symbol",
                status_code=422,
            )
        )

    raw_id, _, raw = body.token.partition(".")
    try:
        key = f"{_RESET_KEY_PREFIX}{UUID(raw_id)}"
        stored = _redis_client().get(key)
    except (ValueError, RedisError):
        return AuthOutcome(error=expired)
    if not stored or not hmac.compare_digest(str(stored), hash_opaque_token(raw)):
        return AuthOutcome(error=expired)

    user = auth_repo.get_user_by_id(session, UUID(raw_id))
    if user is None or user.status == "deactivated":
        return AuthOutcome(error=expired)
    if body.new_password.lower() == user.email:
        return AuthOutcome(
            error=AppError(
                ErrorCode.VALIDATION_ERROR,
                "Password cannot match your email address",
                status_code=422,
            )
        )

    # The link is used up only now; of two requests at once, one deletes the key.
    try:
        if not _redis_client().delete(key):
            return AuthOutcome(error=expired)
    except RedisError:
        return AuthOutcome(error=expired)

    now = clock.now_utc()
    user.password_hash = hash_password(body.new_password)
    user.failed_login_count = 0
    user.locked_until = None
    auth_repo.revoke_all_user_refresh_tokens(session, user_id=user.id, revoked_at=now)
    membership = auth_repo.find_active_membership_for_user(user.id)
    if membership is not None:
        bind_tenant(session, membership.organization_id)
        audit.record(
            session,
            organization_id=membership.organization_id,
            actor_user_id=user.id,
            action="auth.password_reset",
            entity_type="user",
            entity_id=user.id,
            ip=ip,
        )
    return AuthOutcome()


def _change_unavailable() -> AppError:
    return AppError(
        ErrorCode.INTERNAL_ERROR,
        "Your password could not be changed. Try again in a few minutes.",
        status_code=503,
    )


def change_password(
    session: Session,
    *,
    user_id: UUID,
    organization_id: UUID,
    membership_id: UUID,
    body: PasswordChangeRequest,
    ip: str | None = None,
    clock: Clock = system_clock,
) -> AuthOutcome:
    """Verify current password against DB, update password hash, revoke old sessions, and audit."""
    user = auth_repo.get_user_by_id(session, user_id)
    membership = auth_repo.get_membership_by_id(membership_id)
    if (
        user is None
        or user.status != "active"
        or membership is None
        or membership.status != "active"
        or membership.organization_id != organization_id
    ):
        return AuthOutcome(
            error=AppError(ErrorCode.AUTH_REQUIRED, "Account is not active", status_code=401)
        )

    # Someone else may be at this user's screen, so guessing is limited as it is at sign-in.
    # Counted before the check, so many requests at once don't get extra guesses.
    settings = get_settings()
    tries_key = f"{_CHANGE_KEY_PREFIX}{user.id}"
    try:
        client = _redis_client()
        tries = int(client.incr(tries_key))
        if tries == 1:
            client.expire(tries_key, settings.LOGIN_LOCKOUT_MINUTES * 60)
    except RedisError:
        return AuthOutcome(error=_change_unavailable())
    if tries > settings.LOGIN_MAX_FAILURES:
        return AuthOutcome(
            error=AppError(
                ErrorCode.RATE_LIMITED,
                "Too many wrong passwords. "
                f"Wait {settings.LOGIN_LOCKOUT_MINUTES} minutes and try again.",
                status_code=429,
            )
        )
    if not verify_password(body.current_password, user.password_hash):
        # Not 401: the web app would take that for an expired access token and send it again.
        return AuthOutcome(
            error=AppError(
                ErrorCode.AUTH_INVALID_CREDENTIALS,
                "Current password is incorrect",
                status_code=422,
            )
        )

    if body.new_password == body.current_password:
        return AuthOutcome(
            error=AppError(
                ErrorCode.VALIDATION_ERROR,
                "New password must differ from your current password",
                status_code=422,
            )
        )

    if body.new_password.lower() == user.email:
        return AuthOutcome(
            error=AppError(
                ErrorCode.VALIDATION_ERROR,
                "Password cannot match your email address",
                status_code=422,
            )
        )

    # A reset link that was emailed earlier must not undo this change.
    try:
        client.delete(f"{_RESET_KEY_PREFIX}{user.id}")
        client.delete(tries_key)
    except RedisError:
        return AuthOutcome(error=_change_unavailable())

    now = clock.now_utc()
    user.password_hash = hash_password(body.new_password)
    user.failed_login_count = 0
    user.locked_until = None
    auth_repo.revoke_all_user_refresh_tokens(session, user_id=user.id, revoked_at=now)
    bind_tenant(session, organization_id)
    audit.record(
        session,
        organization_id=organization_id,
        actor_user_id=user.id,
        action="auth.password_changed",
        entity_type="user",
        entity_id=user.id,
        ip=ip,
    )
    session.flush()
    token_response, raw_refresh = issue_session(session, user=user, membership=membership, now=now)
    return AuthOutcome(token_response=token_response, refresh_token=raw_refresh)
