"""Optional live test. Use a dedicated test deployment and test-only credentials."""
import asyncio
import os

import pytest
from bson import ObjectId
from pymongo import AsyncMongoClient

from app.repositories.session_repository import SessionRepository


@pytest.mark.skipif(not os.getenv("SESSION_TEST_MONGO_URI"), reason="No test MongoDB configured")
def test_live_rotation():
    asyncio.run(_exercise())


async def _exercise():
    client = AsyncMongoClient(os.environ["SESSION_TEST_MONGO_URI"], serverSelectionTimeoutMS=5000)
    repo = SessionRepository(client["sales_agent_session_tests"])
    user_id = ObjectId()
    session = None
    try:
        session, token = await repo.create(user_id)
        assert await repo.get_active(session.id, ObjectId()) is None
        results = await asyncio.gather(repo.rotate(token), repo.rotate(token))
        assert results.count(None) == 1
        updated, new = next(value for value in results if value is not None)
        assert updated.id == session.id
        assert await repo.rotate(token) is None
        assert not await repo.revoke(session.id, ObjectId())
        assert await repo.revoke(session.id, user_id)
        assert await repo.get_active(session.id, user_id) is None
        assert await repo.rotate(new) is None
    finally:
        try:
            if session is not None:
                await repo.collection.delete_one({"_id": session.id, "user_id": user_id})
        finally:
            await client.close()
