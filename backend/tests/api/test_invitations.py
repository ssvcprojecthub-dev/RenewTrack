"""Inviting, accepting, resending and revoking through the real API (US-03, RT-160)."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.db.session import SystemSessionLocal
from app.integrations.email import OutgoingEmail, PermanentEmailError, TransientEmailError
from app.models import Invitation, Organization
from tests.api.test_access_rules import PW, A, client, loc, member, owner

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
        found = re.search(r"token=(\S+)", self.sent[-1].text)
        assert found
        return found.group(1)


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    monkeypatch.setattr("app.services.auth._check_rate_limit", lambda *a, **k: True)
    box = Outbox()
    monkeypatch.setattr("app.services.invitations.get_email_sender", lambda: box)
    return box


def address():
    return f"new-{uuid4().hex[:10]}@example.com"


def invite(h, email=None, role="staff", locations=()):
    body = {"email": email or address(), "role": role, "location_ids": list(locations)}
    return client().post(f"{A}/org/invites", headers=h, json=body)


def accept(token, name="New Person", password=PW):
    body = {"token": token, "name": name, "password": password}
    return client().post(f"{A}/auth/invites/accept", json=body)


def preview(token):
    return client().post(f"{A}/auth/invites/preview", json={"token": token})


def edit_invite(invite_id, **values):
    with SystemSessionLocal() as s, s.begin():
        row = s.get(Invitation, UUID(invite_id))
        assert row is not None
        for key, value in values.items():
            setattr(row, key, value)


def test_accepting_gives_the_invited_role_and_locations(outbox):
    h, user = owner()
    here, _there = loc(h, "Here"), loc(h, "There")
    email = address()
    r = invite(h, email.upper(), "manager", [here])
    assert r.status_code == 201, r.text
    assert outbox.sent[-1].to.lower() == email
    token = outbox.token()
    assert token not in r.text  # only the person who gets the email may have the link

    assert preview(token).json() == {
        "organization_name": "Org X",
        "email": email,
        "role": "manager",
    }
    r = accept(token, name="  Mia Manager ")
    assert r.status_code == 201, r.text
    assert "rt_refresh" in r.cookies
    me = client().get(
        f"{A}/org/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}
    )
    assert me.json()["organization_id"] == user["organization_id"]
    assert (me.json()["name"], me.json()["role"]) == ("Mia Manager", "manager")
    assert me.json()["location_ids"] == [here]

    r = client().post(f"{A}/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    actions = [e["action"] for e in client().get(f"{A}/audit", headers=h).json()["data"]]
    assert {"invite.created", "invite.accepted"} <= set(actions)


def test_a_link_works_once(outbox):
    h, _ = owner()
    invite(h)
    token = outbox.token()
    assert accept(token).status_code == 201
    r = accept(token)
    assert (r.status_code, r.json()["error"]["code"]) == (410, "INVITE_EXPIRED")
    assert "already been used" in r.json()["error"]["message"]


def test_unknown_expired_and_revoked_links_are_refused(outbox):
    h, _ = owner()
    assert accept("made-up").status_code == 410

    expired = invite(h).json()["id"]
    token = outbox.token()
    edit_invite(expired, expires_at=datetime.now(UTC) - timedelta(minutes=1))
    assert "expired" in preview(token).json()["error"]["message"]
    assert accept(token).status_code == 410

    revoked = invite(h).json()["id"]
    token = outbox.token()
    assert client().delete(f"{A}/org/invites/{revoked}", headers=h).status_code == 204
    assert accept(token).status_code == 410


def test_invites_last_seven_days():
    h, _ = owner()
    left = datetime.fromisoformat(invite(h).json()["expires_at"]) - datetime.now(UTC)
    assert timedelta(days=6, hours=23) < left <= timedelta(days=7)


def test_resending_replaces_the_link(outbox):
    h, _ = owner()
    iid = invite(h).json()["id"]
    old = outbox.token()
    edit_invite(iid, expires_at=datetime.now(UTC) - timedelta(days=1))
    r = client().post(f"{A}/org/invites/{iid}/resend", headers=h)
    assert r.status_code == 200, r.text
    assert accept(old).status_code == 410
    assert accept(outbox.token()).status_code == 201
    assert client().post(f"{A}/org/invites/{iid}/resend", headers=h).status_code == 409
    assert client().delete(f"{A}/org/invites/{iid}", headers=h).status_code == 409


@pytest.mark.parametrize("password", ["short", "alllowercaseletters"])
def test_weak_passwords_are_refused_and_the_link_survives(outbox, password):
    h, _ = owner()
    invite(h)
    assert accept(outbox.token(), password=password).status_code == 422
    assert accept(outbox.token(), name="   ").status_code == 422
    assert accept(outbox.token()).status_code == 201


def test_cannot_invite_someone_twice_or_already_on_the_team():
    h, user = owner()
    email = address()
    assert invite(h, email).status_code == 201
    r = invite(h, email)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "CONFLICT_DUPLICATE_EMAIL")
    assert invite(h, user["email"]).status_code == 409


def test_an_existing_account_elsewhere_cannot_accept(outbox):
    h, _ = owner()
    _, other = owner()
    # The inviter is not told that the address has an account in another organization.
    assert invite(h, other["email"]).status_code == 201
    r = accept(outbox.token())
    assert (r.status_code, r.json()["error"]["code"]) == (409, "CONFLICT_DUPLICATE_EMAIL")
    r = client().post(f"{A}/auth/login", json={"email": other["email"], "password": PW})
    assert r.json()["user"]["organization_id"] == other["organization_id"]


@pytest.mark.parametrize("error", [TransientEmailError("down"), PermanentEmailError("bad")])
def test_nothing_is_saved_when_the_email_fails(outbox, error):
    h, _ = owner()
    email = address()
    outbox.error = error
    assert invite(h, email).status_code in (422, 503)
    assert client().get(f"{A}/org/invites", headers=h).json() == []
    outbox.error = None
    assert invite(h, email).status_code == 201


def test_who_may_invite_whom():
    h, user = owner()
    here = loc(h, "Here")
    ah, _ = member(user["organization_id"], "admin")
    assert invite(h, role="admin").status_code == 201
    assert invite(ah, role="manager").status_code == 201
    assert invite(ah, role="admin").status_code == 403
    assert invite(ah, role="owner").status_code == 403
    assert invite(h, role="wizard").status_code == 422
    for role in ("manager", "staff", "viewer"):
        mh, _ = member(user["organization_id"], role, [here])
        assert invite(mh, role="viewer").status_code == 403


def test_admin_cannot_resend_an_admin_invitation():
    h, user = owner()
    ah, _ = member(user["organization_id"], "admin")
    iid = invite(h, role="admin").json()["id"]
    assert client().post(f"{A}/org/invites/{iid}/resend", headers=ah).status_code == 403


def test_expired_invitations_free_their_seat(outbox):
    h, user = owner()
    with SystemSessionLocal() as s, s.begin():
        org = s.get(Organization, UUID(user["organization_id"]))
        assert org is not None
        org.plan = "free"  # 3 users, the owner included
    first = invite(h).json()["id"]
    assert invite(h).status_code == 201
    r = invite(h)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "PLAN_LIMIT_USERS")

    edit_invite(first, expires_at=datetime.now(UTC) - timedelta(minutes=1))
    assert invite(h).status_code == 201
    # The seat is taken again, so the expired invitation cannot be revived.
    r = client().post(f"{A}/org/invites/{first}/resend", headers=h)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "PLAN_LIMIT_USERS")
