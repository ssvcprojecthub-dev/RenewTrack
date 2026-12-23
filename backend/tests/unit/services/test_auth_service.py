"""Sign-in, lockout, session and password reset rules, without a database (US-02, RT-152)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from redis.exceptions import RedisError

from app.core.errors import ErrorCode
from app.core.security import hash_opaque_token, hash_password, verify_password
from app.integrations.email import PermanentEmailError, TransientEmailError
from app.schemas.auth import (
    LoginRequest,
    PasswordChangeRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
)
from app.services import auth

NOW = datetime(2026, 12, 21, 12, tzinfo=UTC)
SECOND = timedelta(seconds=1)
CLOCK = SimpleNamespace(now_utc=lambda: NOW)
OLD, NEW = "Old-Passw0rd", "New-Passw0rd"
OLD_HASH = hash_password(OLD)


class FakeRedis:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}
        self.ttl: dict[str, int] = {}
        self.down = False

    def _check(self):
        if self.down:
            raise RedisError("down")

    def get(self, key):
        self._check()
        return self.data.get(key)

    def set(self, key, value, ex):
        self._check()
        self.data[key], self.ttl[key] = value, ex

    def delete(self, key):
        self._check()
        return int(self.data.pop(key, None) is not None)

    def incr(self, key):
        self._check()
        self.data[key] = str(int(self.data.get(key, 0)) + 1)
        return int(self.data[key])

    def expire(self, key, seconds):
        self.ttl[key] = seconds


@pytest.fixture
def user():
    return SimpleNamespace(
        id=uuid4(),
        email="asha1@example.com",
        name="Asha",
        status="active",
        password_hash=OLD_HASH,
        failed_login_count=0,
        locked_until=None,
        last_login_at=None,
    )


@pytest.fixture
def repo(user, monkeypatch):
    membership = SimpleNamespace(
        id=uuid4(), organization_id=uuid4(), role="manager", status="active"
    )
    fake = MagicMock()
    fake.get_user_by_email.side_effect = lambda _, email: user if email == user.email else None
    fake.get_user_by_id.side_effect = lambda _, user_id: user if user_id == user.id else None
    fake.find_active_membership_for_user.return_value = membership
    fake.get_membership_by_id.return_value = membership
    monkeypatch.setattr(auth, "auth_repo", fake)
    monkeypatch.setattr(auth, "bind_tenant", MagicMock())
    return fake


@pytest.fixture
def store(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(auth, "_redis_client", lambda: fake)
    return fake


@pytest.fixture
def sender(monkeypatch):
    fake = MagicMock()
    monkeypatch.setattr(auth, "get_email_sender", lambda: fake)
    return fake


pytestmark = pytest.mark.usefixtures("repo", "store", "sender")


def login(password=OLD, email="asha1@example.com"):
    return auth.login(MagicMock(), LoginRequest(email=email, password=password), clock=CLOCK)


def request_reset(email="asha1@example.com"):
    auth.request_password_reset(MagicMock(), PasswordResetRequest(email=email))


def confirm(token, password=NEW):
    body = PasswordResetConfirm(token=token, new_password=password)
    return auth.confirm_password_reset(MagicMock(), body, clock=CLOCK).error


def sent_token(sender):
    return sender.send.call_args.args[0].text.split("token=")[1].split()[0]


# Sign-in and lockout


def test_sign_in_starts_a_14_day_session_and_forgets_earlier_failures(user, repo):
    user.failed_login_count = 4
    outcome = login(email=" ASHA1@example.com ")
    assert outcome.error is None
    assert outcome.token_response.role == "manager"
    assert outcome.token_response.expires_in == 15 * 60
    assert (user.failed_login_count, user.last_login_at) == (0, NOW)
    saved = repo.create_refresh_token.call_args.kwargs
    assert saved["expires_at"] == NOW + timedelta(days=14)
    assert saved["token_hash"] == hash_opaque_token(outcome.refresh_token)


def test_the_fifth_failure_locks_the_account_for_15_minutes(user):
    codes = [login("wrong").error.code for _ in range(5)]
    assert codes == [ErrorCode.AUTH_INVALID_CREDENTIALS] * 4 + [ErrorCode.AUTH_ACCOUNT_LOCKED]
    assert user.locked_until == NOW + timedelta(minutes=15)


def test_the_lock_lasts_until_its_last_second(user):
    user.failed_login_count, user.locked_until = 5, NOW + SECOND
    assert login().error.code is ErrorCode.AUTH_ACCOUNT_LOCKED
    user.locked_until = NOW
    assert login().error is None
    assert user.locked_until is None


def test_after_a_lock_there_are_five_new_attempts(user):
    user.failed_login_count, user.locked_until = 5, NOW
    assert login("wrong").error.code is ErrorCode.AUTH_INVALID_CREDENTIALS
    assert (user.failed_login_count, user.locked_until) == (1, None)


@pytest.mark.parametrize("case", ["unknown", "deactivated", "no_membership", "wrong_password"])
def test_refusals_look_alike_and_all_check_a_password(case, user, repo, monkeypatch):
    check = MagicMock(side_effect=verify_password)
    monkeypatch.setattr(auth, "verify_password", check)
    if case == "deactivated":
        user.status = "deactivated"
    if case == "no_membership":
        repo.find_active_membership_for_user.return_value = None
    email = "nobody@example.com" if case == "unknown" else user.email
    error = login("wrong" if case == "wrong_password" else OLD, email).error
    assert (error.status_code, error.code, error.message) == (
        401,
        ErrorCode.AUTH_INVALID_CREDENTIALS,
        "Invalid email or password",
    )
    check.assert_called_once()  # skipping it would answer faster and give the account away


# Refresh tokens


def refresh_row(**changes):
    row = {"expires_at": NOW + SECOND, "revoked_at": None, "used_at": None}
    ids = {"user_id": uuid4(), "membership_id": uuid4(), "family_id": uuid4()}
    return SimpleNamespace(**{**ids, **row, **changes})


def test_refreshing_uses_up_the_token_and_stays_in_the_family(user, repo):
    row = repo.get_refresh_token_by_hash.return_value = refresh_row(user_id=user.id)
    assert auth.refresh(MagicMock(), "raw", clock=CLOCK).error is None
    assert row.used_at == NOW
    assert repo.create_refresh_token.call_args.kwargs["family_id"] == row.family_id


@pytest.mark.parametrize(
    ("changes", "ends_family"),
    [
        ({"expires_at": NOW}, False),
        ({"revoked_at": NOW - SECOND}, False),
        ({"used_at": NOW - SECOND}, True),  # used twice: it may have been stolen
    ],
)
def test_refused_refresh_tokens(changes, ends_family, user, repo):
    row = refresh_row(user_id=user.id, **changes)
    repo.get_refresh_token_by_hash.return_value = row
    outcome = auth.refresh(MagicMock(), "raw", clock=CLOCK)
    assert outcome.error.code is ErrorCode.AUTH_TOKEN_EXPIRED
    assert outcome.refresh_token is None
    assert repo.revoke_refresh_family.called is ends_family


# Password reset


def test_the_link_lasts_30_minutes_and_only_its_hash_is_stored(store, sender):
    request_reset(" ASHA1@example.com ")
    message = sender.send.call_args.args[0]
    assert message.to == "asha1@example.com"
    assert "30 minutes" in message.text
    links = {k: v for k, v in store.data.items() if k.startswith("pwd_reset:")}
    assert [store.ttl[k] for k in links] == [30 * 60]
    secret = sent_token(sender).split(".")[-1]
    assert secret not in str(links)


@pytest.mark.parametrize("status", ["unknown", "pending", "deactivated"])
def test_only_active_accounts_get_a_link(status, user, sender):
    user.status = status
    request_reset("nobody@example.com" if status == "unknown" else user.email)
    sender.send.assert_not_called()


@pytest.mark.parametrize("error", [TransientEmailError("down"), PermanentEmailError("refused")])
def test_a_failed_email_does_not_reveal_that_the_account_exists(error, sender):
    sender.send.side_effect = error
    request_reset()  # raises nothing
    sender.send.assert_called_once()


def test_a_reset_changes_the_password_unlocks_and_ends_all_sessions(user, repo, sender):
    user.failed_login_count, user.locked_until = 5, NOW + SECOND
    session = MagicMock()
    request_reset()
    token = sent_token(sender)
    assert (
        auth.confirm_password_reset(
            session, PasswordResetConfirm(token=token, new_password=NEW), clock=CLOCK
        ).error
        is None
    )
    assert verify_password(NEW, user.password_hash)
    assert (user.failed_login_count, user.locked_until) == (0, None)
    ended = repo.revoke_all_user_refresh_tokens.call_args.kwargs
    assert ended == {"user_id": user.id, "revoked_at": NOW}
    assert session.add.call_args.args[0].action == "auth.password_reset"
    assert confirm(token, "Third-Passw0rd").code is ErrorCode.AUTH_TOKEN_EXPIRED
    assert verify_password(NEW, user.password_hash)


def test_change_password_verifies_current_updates_hash_and_rotates_sessions(user, repo):
    session = MagicMock()
    membership = repo.get_membership_by_id.return_value
    outcome = auth.change_password(
        session,
        user_id=user.id,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        body=PasswordChangeRequest(current_password=OLD, new_password=NEW),
        ip="203.0.113.10",
        clock=CLOCK,
    )
    assert outcome.error is None
    assert outcome.token_response is not None
    assert outcome.refresh_token is not None
    assert verify_password(NEW, user.password_hash)
    assert repo.revoke_all_user_refresh_tokens.call_args.kwargs == {
        "user_id": user.id,
        "revoked_at": NOW,
    }
    assert session.add.call_args.args[0].action == "auth.password_changed"


def test_change_password_rejects_wrong_current_same_password_or_email(user, repo):
    membership = repo.get_membership_by_id.return_value
    wrong = auth.change_password(
        MagicMock(),
        user_id=user.id,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        body=PasswordChangeRequest(current_password="Wrong-Passw0rd", new_password=NEW),
        clock=CLOCK,
    )
    assert wrong.error is not None and wrong.error.code is ErrorCode.AUTH_INVALID_CREDENTIALS

    reused = auth.change_password(
        MagicMock(),
        user_id=user.id,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        body=PasswordChangeRequest(current_password=OLD, new_password=OLD),
        clock=CLOCK,
    )
    assert reused.error is not None and reused.error.code is ErrorCode.VALIDATION_ERROR

    same_as_email = auth.change_password(
        MagicMock(),
        user_id=user.id,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        body=PasswordChangeRequest(current_password=OLD, new_password="Asha1@Example.com"),
        clock=CLOCK,
    )
    assert (
        same_as_email.error is not None and same_as_email.error.code is ErrorCode.VALIDATION_ERROR
    )


def change(user, repo, current=OLD, new=NEW):
    membership = repo.get_membership_by_id.return_value
    return auth.change_password(
        MagicMock(),
        user_id=user.id,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        body=PasswordChangeRequest(current_password=current, new_password=new),
        clock=CLOCK,
    ).error


def test_the_current_password_cannot_be_guessed_without_limit(user, repo, store):
    for _ in range(5):
        assert change(user, repo, current=NEW).status_code == 422
    assert change(user, repo).code is ErrorCode.RATE_LIMITED  # even the right one
    assert verify_password(OLD, user.password_hash)
    assert store.ttl[f"pwd_change:{user.id}"] == 15 * 60

    store.data.clear()  # the wait is over
    assert change(user, repo) is None
    assert store.data == {}


def test_a_changed_password_cancels_reset_links(user, repo, sender):
    request_reset()
    token = sent_token(sender)
    assert change(user, repo) is None
    assert confirm(token, "Third-Passw0rd").code is ErrorCode.AUTH_TOKEN_EXPIRED
    assert verify_password(NEW, user.password_hash)


def test_the_password_stays_when_attempts_cannot_be_counted(user, repo, store):
    store.down = True
    assert change(user, repo).status_code == 503
    assert verify_password(OLD, user.password_hash)


def test_a_new_link_replaces_the_previous_one(user, sender):
    request_reset()
    first = sent_token(sender)
    request_reset()
    assert confirm(first).code is ErrorCode.AUTH_TOKEN_EXPIRED
    assert confirm(sent_token(sender)) is None


@pytest.mark.parametrize("password", ["onlylowercase", "lower12345678", "Asha1@Example.com"])
def test_a_refused_password_does_not_use_up_the_link(password, user, sender):
    request_reset()
    token = sent_token(sender)
    assert confirm(token, password).code is ErrorCode.VALIDATION_ERROR
    assert user.password_hash == OLD_HASH
    assert confirm(token) is None


@pytest.mark.parametrize("token", ["", "x", "not-an-id.x", f"{uuid4()}.x", "é.é"])
def test_made_up_links_are_refused(token):
    assert confirm(token).code is ErrorCode.AUTH_TOKEN_EXPIRED


def test_a_guess_does_not_use_up_someones_link(user, sender):
    request_reset()
    assert confirm(f"{user.id}.guess").code is ErrorCode.AUTH_TOKEN_EXPIRED
    assert confirm(sent_token(sender)) is None


def test_deactivated_people_cannot_use_an_earlier_link(user, sender):
    request_reset()
    user.status = "deactivated"
    assert confirm(sent_token(sender)).code is ErrorCode.AUTH_TOKEN_EXPIRED
    assert user.password_hash == OLD_HASH


def test_resets_wait_while_redis_is_down(user, store, sender):
    request_reset()
    token = sent_token(sender)
    store.down = True
    assert confirm(token).code is ErrorCode.AUTH_TOKEN_EXPIRED
    sender.send.reset_mock()
    request_reset()
    sender.send.assert_not_called()


# Rate limits


def test_the_rate_limit_counts_per_key_within_a_window(store):
    def allowed(key):
        return auth._check_rate_limit(key, limit=2, window_seconds=60)

    assert [allowed("a"), allowed("a"), allowed("a"), allowed("b")] == [True, True, False, True]
    assert set(store.ttl.values()) == {60}


def test_people_can_still_sign_in_while_redis_is_down(store):
    store.down = True
    assert auth._check_rate_limit("a", limit=0, window_seconds=60)
