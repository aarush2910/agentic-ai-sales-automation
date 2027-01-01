import secrets
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from bson import ObjectId

from app.core.access_tokens import (
    AccessIdentity, InvalidAccessToken, create_access_token, verify_access_token,
)
from app.models.session import SessionModel


@pytest.fixture(autouse=True)
def key(monkeypatch):
    secret = secrets.token_bytes(32)
    monkeypatch.setenv("SALES_JWT_KEY", secret.hex())
    return secret


@pytest.fixture
def session():
    return SessionModel(
        user_id=ObjectId(), refresh_token_hash="test-only",
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )


def test_round_trip(session):
    result = create_access_token(session)
    assert result.expires_in == 900
    assert result.token_type == "bearer"
    assert verify_access_token(result.access_token) == AccessIdentity(session.user_id, session.id)
    assert create_access_token(session).access_token != result.access_token


def test_short_session(session):
    session.expires_at = datetime.now(UTC) + timedelta(seconds=60)
    assert 0 < create_access_token(session).expires_in <= 60


def test_revoked(session):
    session.is_revoked = True
    with pytest.raises(ValueError):
        create_access_token(session)


def test_wrong_key(session, monkeypatch):
    token = create_access_token(session).access_token
    monkeypatch.setenv("SALES_JWT_KEY", secrets.token_hex(32))
    with pytest.raises(InvalidAccessToken):
        verify_access_token(token)


@pytest.mark.parametrize("field,value", [
    ("iss", "another"), ("aud", "another"), ("token_use", "refresh"),
    ("sid", "invalid"), ("sub", "bad"), ("exp", 1), ("iat", 1),
    ("exp", "invalid"), ("jti", None),
])
def test_invalid_claims(session, key, field, value):
    token = create_access_token(session).access_token
    claims = jwt.decode(token, key, algorithms=["HS256"], audience="sales-agent-api")
    if value is None:
        del claims[field]
    else:
        claims[field] = value
    with pytest.raises(InvalidAccessToken):
        verify_access_token(jwt.encode(claims, key, algorithm="HS256"))


def test_bad_format():
    with pytest.raises(InvalidAccessToken):
        verify_access_token("invalid")


def test_missing_key(monkeypatch, session):
    monkeypatch.delenv("SALES_JWT_KEY")
    with pytest.raises(RuntimeError):
        create_access_token(session)
