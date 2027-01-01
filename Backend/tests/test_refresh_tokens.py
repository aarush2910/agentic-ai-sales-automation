from datetime import timedelta

import pytest
from bson import BSON, ObjectId
from pydantic import SecretStr

from app.core.refresh_tokens import (
    create_refresh_session, hash_refresh_token, issue_refresh_token,
    refresh_session_id, verify_refresh_token,
)
from app.models.auth_base import utc_now
from app.models.session import SessionModel


def test_bson_round_trip():
    user_id = ObjectId()
    session, token = create_refresh_session(user_id)
    document = session.to_document()
    assert document["refresh_token_hash"] == hash_refresh_token(token).get_secret_value()
    encoded = BSON.encode(document)
    assert token.get_secret_value().encode() not in encoded
    restored = SessionModel.model_validate(encoded.decode())
    assert restored.user_id == user_id
    assert refresh_session_id(token) == restored.id
    assert restored.expires_at - restored.created_at == timedelta(days=7)
    assert verify_refresh_token(token, restored)


def test_masking():
    session, token = create_refresh_session(ObjectId())
    assert token.get_secret_value() not in repr(token)
    assert "refresh_token_hash" not in session.model_dump()
    assert session.refresh_token_hash.get_secret_value() not in repr(session)


def test_same_id_different_secret():
    session, original = create_refresh_session(ObjectId())
    new = issue_refresh_token(session.id)
    assert new != original
    assert not verify_refresh_token(new, session)
    session.refresh_token_hash = hash_refresh_token(new)
    assert not verify_refresh_token(original, session)
    assert verify_refresh_token(new, session)


def test_wrong_session():
    user_id = ObjectId()
    first, token = create_refresh_session(user_id)
    second, _ = create_refresh_session(user_id)
    assert first.id != second.id
    assert not verify_refresh_token(token, second)


def test_revoked():
    session, token = create_refresh_session(ObjectId())
    session.is_revoked = True
    assert not verify_refresh_token(token, session)


def test_expired():
    session, token = create_refresh_session(ObjectId())
    session.created_at = utc_now() - timedelta(days=8)
    session.expires_at = utc_now() - timedelta(days=1)
    assert not verify_refresh_token(token, session)


@pytest.mark.parametrize("raw", [
    "", "invalid", "a"*24 + "." + "b"*63, "z"*24 + "." + "b"*64,
    "a"*24 + "." + "b"*64 + "\n", "a"*24 + "." + "é"*64,
])
def test_bad_format(raw):
    session, _ = create_refresh_session(ObjectId())
    token = SecretStr(raw)
    assert refresh_session_id(token) is None
    assert not verify_refresh_token(token, session)
    with pytest.raises(ValueError):
        hash_refresh_token(token)
