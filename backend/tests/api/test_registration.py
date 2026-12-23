"""Registering an organization and confirming the email address (US-01, RT-144, RT-145)."""

from __future__ import annotations

import re
from uuid import UUID, uuid4

import pytest

from app.db.session import SystemSessionLocal
from app.integrations.email import OutgoingEmail, TransientEmailError
from app.models import User
from tests.api.test_access_rules import PW, A, client

pytestmark = pytest.mark.db


class Outbox:
    def __init__(self) -> None:
        self.sent: list[OutgoingEmail] = []
        self.error: Exception | None = None

    def send(self, msg: OutgoingEmail) -> None:
        if self.error:
            raise self.error
        self.sent.append(msg)

    def token(self) -> str:
        found = re.search(r"/verify-email\?token=(\S+)", self.sent[-1].text)
        assert found
        return found.group(1)


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    box = Outbox()
    monkeypatch.setattr("app.services.mail.get_email_sender", lambda: box)
    return box


def address():
    return f"reg-{uuid4().hex[:10]}@example.com"


def register(email, /, **changes):
    body = {
        "organization_name": "Acme Clinic",
        "name": "Asha Rao",
        "email": email,
        "password": PW,
        "timezone": "Asia/Kolkata",
    }
    return client().post(f"{A}/auth/register", json={**body, **changes})


def login(email, password=PW):
    return client().post(f"{A}/auth/login", json={"email": email, "password": password})


def verify(token):
    return client().post(f"{A}/auth/verify-email", json={"token": token})


def resend(email):
    return client().post(f"{A}/auth/verify-email/resend", json={"email": email})


def test_the_account_works_only_after_the_email_is_confirmed(outbox):
    email = address()
    r = register(email)
    assert r.status_code == 201, r.text
    assert r.json() == {"email": email}  # no session, and the link is only in the email
    assert "rt_refresh" not in r.cookies
    assert outbox.sent[-1].to == email

    r = login(email)
    assert (r.status_code, r.json()["error"]["code"]) == (403, "AUTH_EMAIL_NOT_VERIFIED")

    assert verify(outbox.token()).status_code == 204
    r = login(email)
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "owner"
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    org = client().get(f"{A}/org", headers=h).json()
    assert (org["name"], org["default_timezone"]) == ("Acme Clinic", "Asia/Kolkata")
    actions = {e["action"] for e in client().get(f"{A}/audit", headers=h).json()["data"]}
    assert {"auth.registered", "auth.email_verified"} <= actions


def test_only_the_password_holder_learns_the_email_is_unconfirmed():
    email = address()
    register(email)
    r = login(email, "Wrong-password-1")
    assert (r.status_code, r.json()["error"]["code"]) == (401, "AUTH_INVALID_CREDENTIALS")


def test_a_link_works_once(outbox):
    register(address())
    token = outbox.token()
    assert verify(token).status_code == 204
    r = verify(token)
    assert (r.status_code, r.json()["error"]["code"]) == (400, "AUTH_TOKEN_EXPIRED")


@pytest.mark.parametrize("token", ["x", "not-a-uuid.abc", f"{uuid4()}.abc", "é.é"])
def test_made_up_links_are_refused(token):
    assert verify(token).status_code == 400


def test_links_last_48_hours(outbox):
    from app.services.auth import _redis_client

    register(address())
    user_id = outbox.token().split(".")[0]
    assert 47 * 3600 < _redis_client().ttl(f"email_verify:{user_id}") <= 48 * 3600


def test_resending_replaces_the_link(outbox):
    email = address()
    register(email)
    old = outbox.token()
    assert resend(email.upper()).status_code == 204
    assert verify(old).status_code == 400
    assert verify(outbox.token()).status_code == 204


def test_resending_never_reveals_whether_an_account_exists(outbox):
    assert resend(address()).status_code == 204
    assert outbox.sent == []
    email = address()
    register(email)
    verify(outbox.token())
    sent = len(outbox.sent)
    assert resend(email).status_code == 204  # already confirmed: nothing to send
    assert len(outbox.sent) == sent
    outbox.error = TransientEmailError("down")
    register(address())
    assert resend(email).status_code == 204


def test_an_unconfirmed_sign_up_does_not_block_the_address(outbox):
    email = address()
    register(email, organization_name="Squatter Ltd", password="Someone-else-1")
    squatters_link = outbox.token()
    assert register(email, organization_name="Real Clinic").status_code == 201
    assert verify(squatters_link).status_code == 400
    assert verify(outbox.token()).status_code == 204

    assert login(email, "Someone-else-1").status_code == 401
    h = {"Authorization": f"Bearer {login(email).json()['access_token']}"}
    assert client().get(f"{A}/org", headers=h).json()["name"] == "Real Clinic"

    r = register(email)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "CONFLICT_DUPLICATE_EMAIL")


def test_nothing_is_saved_when_the_email_fails(outbox):
    email = address()
    outbox.error = TransientEmailError("down")
    assert register(email).status_code == 503
    assert login(email).status_code == 401
    outbox.error = None
    assert register(email).status_code == 201


def test_too_many_emails_to_one_address_are_stopped(outbox):
    email = address()
    codes = [register(email).status_code for _ in range(6)]
    assert codes == [201] * 5 + [429]
    assert resend(email).status_code == 204
    assert len(outbox.sent) == 5


def test_a_deactivated_account_cannot_be_reopened_with_an_old_link(outbox):
    register(address())
    token = outbox.token()
    with SystemSessionLocal() as s, s.begin():
        user = s.get(User, UUID(token.split(".")[0]))
        assert user is not None
        user.status = "deactivated"
    assert verify(token).status_code == 400


@pytest.mark.parametrize(
    "changes",
    [
        {"password": "short"},
        {"password": "alllowercaseletters"},
        {"email": "not-an-email"},
        {"organization_name": "A"},
        {"name": ""},
        {"timezone": "Mars/Base"},
    ],
)
def test_invalid_details_are_refused(outbox, changes):
    assert register(address(), **changes).status_code == 422
    assert outbox.sent == []


def test_the_password_cannot_be_the_email_address():
    email = f"Reg-{uuid4().hex[:10]}@example.com"
    assert register(email, password=email).status_code == 422
