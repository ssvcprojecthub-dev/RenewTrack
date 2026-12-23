"""Signing in and out, sessions and password reset through the API (US-02, RT-153)."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_opaque_token
from app.db.session import SystemSessionLocal
from app.integrations.email import OutgoingEmail, PermanentEmailError
from app.main import app
from app.models import RefreshToken, User
from app.services import auth as auth_service
from tests.api.test_access_rules import PW, A, client, member, owner

pytestmark = pytest.mark.db
NEW_PW = "An0ther-Password!"


class Outbox:
    def __init__(self) -> None:
        self.sent: list[OutgoingEmail] = []
        self.error: Exception | None = None

    def send(self, msg: OutgoingEmail) -> None:
        if self.error:
            raise self.error
        self.sent.append(msg)

    def token(self) -> str:
        found = re.search(r"/reset-password\?token=(\S+)", self.sent[-1].text)
        assert found
        return found.group(1)


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    box = Outbox()
    monkeypatch.setattr("app.services.auth.get_email_sender", lambda: box)
    return box


@pytest.fixture
def email():
    return owner()[1]["email"]


def login(email, password=PW, c=None):
    return (c or client()).post(f"{A}/auth/login", json={"email": email, "password": password})


def signed_in(email):
    c = client()
    assert login(email, c=c).status_code == 200
    return c


def refresh(c):
    return c.post(f"{A}/auth/refresh").status_code


def forgot(email):
    return client().post(f"{A}/auth/password-reset/request", json={"email": email})


def reset(token, password=NEW_PW):
    return client().post(
        f"{A}/auth/password-reset/confirm", json={"token": token, "new_password": password}
    )


def failure(r):
    return r.status_code, r.json()["error"]["code"]


def change_user(email, **changes):
    with SystemSessionLocal() as s, s.begin():
        user = s.scalars(select(User).where(User.email == email)).one()
        for name, value in changes.items():
            setattr(user, name, value)


# Sign-in


def test_the_refresh_token_is_only_in_a_protected_cookie(email):
    r = login(f" {email.upper()} ")
    assert r.status_code == 200, r.text
    cookie = r.headers["set-cookie"]
    for part in ("HttpOnly", "SameSite=strict", "Path=/api/v1/auth;", "Max-Age=1209600"):
        assert part in cookie
    assert r.cookies["rt_refresh"] not in r.text


def test_every_refusal_gives_the_same_answer(email):
    wrong = login(email, "Wrong-password-1")
    unknown = login(f"nobody-{uuid4().hex}@example.com")
    change_user(email, status="deactivated")
    deactivated = login(email)
    answers = [
        (r.status_code, r.json()["error"]["code"], r.json()["error"]["message"])
        for r in (wrong, unknown, deactivated)
    ]
    assert answers == [(401, "AUTH_INVALID_CREDENTIALS", "Invalid email or password")] * 3


@pytest.mark.parametrize("body", [{}, {"email": "x", "password": PW}, {"email": "a@example.com"}])
def test_incomplete_sign_ins_are_refused(body):
    assert client().post(f"{A}/auth/login", json=body).status_code == 422


def test_a_lock_ends_after_15_minutes(email):
    for _ in range(5):
        locked = login(email, "Wrong-password-1")
    assert failure(locked) == (423, "AUTH_ACCOUNT_LOCKED")
    with SystemSessionLocal() as s:
        until = s.scalars(select(User.locked_until).where(User.email == email)).one()
    assert until is not None
    left = until - datetime.now(UTC)
    assert timedelta(minutes=14) < left <= timedelta(minutes=15)
    change_user(email, locked_until=datetime.now(UTC) - timedelta(seconds=1))
    assert login(email).status_code == 200


def test_sign_ins_are_limited_per_address(monkeypatch, email):
    monkeypatch.setattr(auth_service, "_LOGIN_RATE_LIMIT_PER_IP", 2)
    key = uuid4().int
    ip = f"2001:db8::{key >> 112:x}:{key >> 96 & 0xFFFF:x}:{key >> 80 & 0xFFFF:x}"
    here = TestClient(app, client=(ip, 1234))
    assert [login(email, c=here).status_code for _ in range(3)] == [200, 200, 429]
    assert login(email, c=TestClient(app, client=("2001:db8::1", 1234))).status_code == 200


# Sessions


def test_signing_out_ends_this_session_only(email):
    here, elsewhere = signed_in(email), signed_in(email)
    stolen = here.cookies["rt_refresh"]
    r = here.post(f"{A}/auth/logout")
    assert r.status_code == 204
    assert "rt_refresh" not in here.cookies
    thief = client()
    thief.cookies.set("rt_refresh", stolen)
    assert refresh(thief) == 401
    assert refresh(elsewhere) == 200


def test_signing_out_without_a_session_is_fine():
    assert client().post(f"{A}/auth/logout").status_code == 204


@pytest.mark.parametrize("cookie", [None, "made-up"])
def test_refreshing_needs_a_real_cookie(cookie):
    c = client()
    if cookie:
        c.cookies.set("rt_refresh", cookie)
    assert failure(c.post(f"{A}/auth/refresh")) == (401, "AUTH_TOKEN_EXPIRED")


def test_sessions_end_after_14_days(email):
    c = signed_in(email)
    with SystemSessionLocal() as s, s.begin():
        digest = hash_opaque_token(c.cookies["rt_refresh"])
        row = s.scalars(select(RefreshToken).where(RefreshToken.token_hash == digest)).one()
        assert row.expires_at - datetime.now(UTC) > timedelta(days=13, hours=23)
        row.expires_at = datetime.now(UTC)
    assert refresh(c) == 401


@pytest.mark.parametrize("role", ["admin", "manager", "staff", "viewer"])
def test_a_session_has_the_persons_own_role_and_organization(role):
    _, me = owner()
    h, _ = member(me["organization_id"], role)
    seen = client().get(f"{A}/org/me", headers=h).json()
    assert seen["role"] == role
    assert client().get(f"{A}/org", headers=h).json()["id"] == me["organization_id"]


def test_requests_need_a_valid_access_token(email):
    token = login(email).json()["access_token"]
    s = get_settings()
    claims = jwt.decode(token, options={"verify_signature": False})
    old = {**claims, "exp": datetime.now(UTC) - timedelta(seconds=1)}
    expired = jwt.encode(old, s.JWT_SECRET.get_secret_value(), algorithm=s.JWT_ALGORITHM)
    forged = jwt.encode(claims, "another-secret-000000000000000000000", algorithm="HS256")
    unsigned = jwt.encode(claims, None, algorithm="none")

    def ask(t):
        return client().get(f"{A}/org", headers={"Authorization": f"Bearer {t}"} if t else {})

    assert ask(token).status_code == 200
    assert failure(ask(expired)) == (401, "AUTH_TOKEN_EXPIRED")
    assert [ask(t).status_code for t in (None, forged, unsigned, "x")] == [401] * 4


# Password reset


def test_a_reset_replaces_the_password_and_ends_every_session(email, outbox):
    sessions = [signed_in(email), signed_in(email)]
    assert forgot(email.upper()).status_code == 204
    assert outbox.sent[-1].to == email
    token = outbox.token()
    assert reset(token).status_code == 204
    assert [refresh(c) for c in sessions] == [401, 401]
    assert failure(login(email)) == (401, "AUTH_INVALID_CREDENTIALS")
    assert login(email, NEW_PW).status_code == 200
    assert failure(reset(token, "Th1rd-Password!")) == (400, "AUTH_TOKEN_EXPIRED")


def test_a_reset_unlocks_the_account(email, outbox):
    for _ in range(5):
        login(email, "Wrong-password-1")
    assert login(email).status_code == 423
    forgot(email)
    assert reset(outbox.token()).status_code == 204
    assert login(email, NEW_PW).status_code == 200


def test_only_the_newest_link_works(email, outbox):
    forgot(email)
    first = outbox.token()
    forgot(email)
    assert failure(reset(first)) == (400, "AUTH_TOKEN_EXPIRED")
    assert reset(outbox.token()).status_code == 204


def test_asking_never_reveals_whether_an_account_exists(email, outbox):
    known = forgot(email)
    unknown = forgot(f"nobody-{uuid4().hex}@example.com")
    outbox.error = PermanentEmailError("refused")
    undeliverable = forgot(email)
    change_user(email, status="deactivated")
    deactivated = forgot(email)
    answers = {(r.status_code, r.text) for r in (known, unknown, undeliverable, deactivated)}
    assert answers == {(204, "")}
    assert len(outbox.sent) == 1


@pytest.mark.parametrize("password", ["Sh0rt!", "onlylowercase", "their own email"])
def test_a_weak_password_is_refused_and_the_link_still_works(password, email, outbox):
    forgot(email)
    token = outbox.token()
    weak = email.capitalize() if password == "their own email" else password
    assert failure(reset(token, weak)) == (422, "VALIDATION_ERROR")
    assert login(email).status_code == 200
    assert reset(token).status_code == 204


def test_one_address_gets_at_most_five_links_in_five_minutes(email, outbox):
    assert {forgot(email).status_code for _ in range(7)} == {204}
    assert len(outbox.sent) == 5


def test_authenticated_password_change_updates_database_and_rotates_sessions(email):
    current = signed_in(email)
    other = signed_in(email)
    access_token = login(email, c=current).json()["access_token"]

    bad = current.post(
        f"{A}/auth/password/change",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"current_password": "Wrong-Password-1!", "new_password": NEW_PW},
    )
    assert failure(bad) == (422, "AUTH_INVALID_CREDENTIALS")

    same = current.post(
        f"{A}/auth/password/change",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"current_password": PW, "new_password": PW},
    )
    assert failure(same) == (422, "VALIDATION_ERROR")

    changed = current.post(
        f"{A}/auth/password/change",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"current_password": PW, "new_password": NEW_PW},
    )
    assert changed.status_code == 200, changed.text
    assert "rt_refresh" in changed.cookies
    assert refresh(other) == 401
    assert refresh(current) == 200
    assert failure(login(email, PW)) == (401, "AUTH_INVALID_CREDENTIALS")
    assert login(email, NEW_PW).status_code == 200


def test_a_changed_password_cancels_reset_links_and_limits_guesses(email, outbox):
    c = client()
    headers = {"Authorization": f"Bearer {login(email, c=c).json()['access_token']}"}

    def change(current, new):
        return c.post(
            f"{A}/auth/password/change",
            headers=headers,
            json={"current_password": current, "new_password": new},
        )

    forgot(email)
    assert change(PW, NEW_PW).status_code == 200
    assert failure(reset(outbox.token(), PW)) == (400, "AUTH_TOKEN_EXPIRED")

    for _ in range(5):
        assert failure(change(PW, "Third-Passw0rd")) == (422, "AUTH_INVALID_CREDENTIALS")
    assert failure(change(NEW_PW, "Third-Passw0rd")) == (429, "RATE_LIMITED")
    assert login(email, NEW_PW).status_code == 200  # signing in is not affected
