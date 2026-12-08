"""Password hashing and token primitives (ADR-0006)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from app.core import security
from app.core.config import get_settings


def test_hash_and_verify_password_round_trip() -> None:
    hashed = security.hash_password("Correct-Horse-9")

    assert hashed != "Correct-Horse-9"
    assert security.verify_password("Correct-Horse-9", hashed)
    assert not security.verify_password("wrong-password", hashed)
    assert not security.needs_rehash(hashed)


def test_access_token_round_trip_carries_identity_claims() -> None:
    user_id, org_id, membership_id = uuid4(), uuid4(), uuid4()

    token = security.create_access_token(
        user_id=user_id, org_id=org_id, membership_id=membership_id, role="admin"
    )
    claims = security.decode_access_token(token)

    assert claims["sub"] == str(user_id)
    assert claims["org"] == str(org_id)
    assert claims["mid"] == str(membership_id)
    assert claims["role"] == "admin"
    assert claims["type"] == "access"


def _encode(payload: dict[str, object]) -> str:
    s = get_settings()
    return jwt.encode(payload, s.JWT_SECRET.get_secret_value(), algorithm=s.JWT_ALGORITHM)


def test_decode_rejects_non_access_token() -> None:
    exp = datetime.now(UTC) + timedelta(minutes=5)
    token = _encode({"sub": "u", "org": "o", "mid": "m", "exp": exp, "type": "refresh"})

    with pytest.raises(jwt.InvalidTokenError, match="wrong token type"):
        security.decode_access_token(token)


def test_decode_rejects_expired_token() -> None:
    exp = datetime.now(UTC) - timedelta(minutes=1)
    token = _encode({"sub": "u", "org": "o", "mid": "m", "exp": exp, "type": "access"})

    with pytest.raises(jwt.ExpiredSignatureError):
        security.decode_access_token(token)


def test_decode_rejects_missing_required_claims() -> None:
    exp = datetime.now(UTC) + timedelta(minutes=5)
    token = _encode({"sub": "u", "exp": exp, "type": "access"})

    with pytest.raises(jwt.MissingRequiredClaimError):
        security.decode_access_token(token)


def test_decode_rejects_tampered_signature() -> None:
    token = security.create_access_token(
        user_id=uuid4(), org_id=uuid4(), membership_id=uuid4(), role="viewer"
    )
    forged = jwt.encode(
        jwt.decode(token, options={"verify_signature": False}),
        "other-secret-0000000000000000000000",
    )

    with pytest.raises(jwt.InvalidSignatureError):
        security.decode_access_token(forged)


def test_opaque_token_stores_only_its_hash() -> None:
    raw, digest = security.generate_opaque_token()
    raw2, _ = security.generate_opaque_token()

    assert raw != raw2
    assert digest == security.hash_opaque_token(raw)
    assert raw not in digest
    assert len(digest) == 64
