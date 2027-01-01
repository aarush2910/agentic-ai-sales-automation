"""Opt-in only. Use a transaction-capable, dedicated test deployment."""
import asyncio
import os
from uuid import uuid4

import pytest
from bson import ObjectId
from pymongo import AsyncMongoClient

from app.database.indexes import create_indexes
from app.schemas.auth import OrganizationCreate, RegisterRequest
from app.services.auth_service import AuthService, RegistrationConflict


@pytest.mark.skipif(not os.getenv("REGISTRATION_TEST_MONGO_URI"), reason="Test MongoDB not set")
def test_live_registration_rollback():
    asyncio.run(_exercise())


async def _exercise():
    client = AsyncMongoClient(os.environ["REGISTRATION_TEST_MONGO_URI"],
                              serverSelectionTimeoutMS=5000)
    db = client["sales_agent_registration_tests"]
    tag = uuid4().hex
    emails = [f"{tag}-{i}@example.com" for i in range(2)]
    org = OrganizationCreate(name="Test Team", slug=f"test-{tag}")

    def signup(email):
        return RegisterRequest(full_name="Demo", email=email, password=uuid4().hex)

    try:
        await create_indexes(db)
        service = AuthService(db)
        first = await service.register(signup(emails[0]), org)
        assert await db.memberships.find_one({
            "user_id": ObjectId(first.user.id),
            "organization_id": ObjectId(first.organization.id), "role": "owner",
        })
        with pytest.raises(RegistrationConflict):
            await service.register(signup(emails[1]), org)
        assert await db.users.find_one({"email": emails[1]}) is None
    finally:
        try:
            row = await db.organizations.find_one({"slug": org.slug})
            if row:
                await db.memberships.delete_many({"organization_id": row["_id"]})
                await db.organizations.delete_one({"_id": row["_id"]})
            await db.users.delete_many({"email": {"$in": emails}})
        finally:
            await client.close()
