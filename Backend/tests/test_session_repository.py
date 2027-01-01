import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from bson import ObjectId
from pydantic import SecretStr
from pymongo import ReturnDocument
from pymongo.errors import ConnectionFailure

from app.core.refresh_tokens import (
    create_refresh_session, hash_refresh_token, issue_refresh_token, verify_refresh_token,
)
from app.models.auth_base import utc_now
from app.repositories.session_repository import SessionRepository

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def sessions():
    collection = AsyncMock()
    collection.insert_one.return_value = MagicMock(acknowledged=True)
    return SessionRepository({"sessions": collection})


def check_active(query, sid):
    assert query["_id"] == sid
    assert query["is_revoked"] is False
    now = query["created_at"]["$lte"]
    assert query["expires_at"] == {"$gt": now}
    assert now.tzinfo is not None


async def test_create(sessions):
    user_id = ObjectId()
    session, token = await sessions.create(user_id)
    assert session.user_id == user_id
    assert verify_refresh_token(token, session)
    sessions.collection.insert_one.assert_awaited_once_with(session.to_document())
    assert token.get_secret_value() not in str(session.to_document())


async def test_unacknowledged(sessions):
    sessions.collection.insert_one.return_value.acknowledged = False
    with pytest.raises(RuntimeError):
        await sessions.create(ObjectId())


async def test_lookup(sessions):
    session, _ = create_refresh_session(ObjectId())
    find = sessions.collection.find_one
    find.return_value = session.to_document()
    assert await sessions.get_active(session.id, session.user_id) == session
    query = find.await_args.args[0]
    check_active(query, session.id)
    assert query["user_id"] == session.user_id


async def test_missing(sessions):
    sessions.collection.find_one.return_value = None
    assert await sessions.get_active(ObjectId(), ObjectId()) is None


async def test_invalid_format(sessions):
    assert await sessions.rotate(SecretStr("bad")) is None
    sessions.collection.find_one_and_update.assert_not_awaited()


async def test_database_error_propagates(sessions):
    _, token = create_refresh_session(ObjectId())
    sessions.collection.find_one_and_update.side_effect = ConnectionFailure()
    with pytest.raises(ConnectionFailure):
        await sessions.rotate(token)


@pytest.mark.parametrize("count", [0, 1])
async def test_revoke(sessions, count):
    sid, uid = ObjectId(), ObjectId()
    update = sessions.collection.update_one
    update.return_value = MagicMock(modified_count=count)
    assert await sessions.revoke(sid, uid) is bool(count)
    update.assert_awaited_once_with(
        {"_id": sid, "user_id": uid, "is_revoked": False},
        {"$set": {"is_revoked": True}},
    )


def simulate_atomic_update(sessions, session):
    # Model the MongoDB single-document operation in memory, not a live server.
    doc = session.to_document()

    async def update(query, change, *, return_document):
        await asyncio.sleep(0)
        check_active(query, session.id)
        assert return_document == ReturnDocument.AFTER
        assert set(change) == {"$set"}
        assert set(change["$set"]) == {"refresh_token_hash"}
        if (
            doc["is_revoked"] != query["is_revoked"]
            or doc["created_at"] > query["created_at"]["$lte"]
            or doc["expires_at"] <= query["expires_at"]["$gt"]
            or doc["refresh_token_hash"] != query["refresh_token_hash"]
        ):
            return None
        doc.update(change["$set"])
        return doc.copy()

    sessions.collection.find_one_and_update.side_effect = update


async def test_concurrent_rotation_and_replay(sessions):
    session, token = create_refresh_session(ObjectId())
    simulate_atomic_update(sessions, session)
    results = await asyncio.gather(sessions.rotate(token), sessions.rotate(token))
    assert results.count(None) == 1
    updated, new = next(item for item in results if item is not None)
    assert updated.refresh_token_hash == hash_refresh_token(new)
    assert updated.expires_at == session.expires_at
    assert verify_refresh_token(new, updated)
    assert await sessions.rotate(token) is None
    assert await sessions.rotate(new) is not None


@pytest.mark.parametrize("case", ["wrong_secret", "expired", "revoked", "future"])
async def test_rejected(sessions, case):
    session, token = create_refresh_session(ObjectId())
    if case == "wrong_secret":
        token = issue_refresh_token(session.id)
    elif case == "expired":
        session.created_at = utc_now() - timedelta(days=8)
        session.expires_at = utc_now() - timedelta(days=1)
    elif case == "revoked":
        session.is_revoked = True
    else:
        session.created_at = utc_now() + timedelta(days=1)
    simulate_atomic_update(sessions, session)
    assert await sessions.rotate(token) is None
