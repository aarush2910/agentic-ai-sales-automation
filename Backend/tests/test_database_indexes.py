"""Check the startup index requests without connecting to MongoDB."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pymongo.errors import OperationFailure

from app.database.indexes import create_indexes


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def db():
    return SimpleNamespace(**{
        name: SimpleNamespace(create_index=AsyncMock())
        for name in ("leads", "users", "organizations", "memberships", "sessions")
    })


@pytest.mark.anyio
@pytest.mark.parametrize(
    "collection, keys, index_name",
    [
        ("leads", [("organization_id", 1), ("email", 1)], "uq_leads_organization_email"),
        ("users", [("email", 1)], "uq_users_email"),
        ("organizations", [("slug", 1)], "uq_organizations_slug"),
        (
            "memberships",
            [("user_id", 1), ("organization_id", 1)],
            "uq_memberships_user_organization",
        ),
    ],
)
async def test_unique_indexes(db, collection, keys, index_name):
    await create_indexes(db)
    getattr(db, collection).create_index.assert_awaited_once_with(
        keys, unique=True, name=index_name
    )


@pytest.mark.anyio
async def test_session_cleanup_uses_absolute_expiry(db):
    await create_indexes(db)
    db.sessions.create_index.assert_awaited_once_with(
        [("expires_at", 1)], expireAfterSeconds=0, name="ttl_sessions_expires_at"
    )


@pytest.mark.anyio
async def test_index_failure_propagates_to_startup(db):
    db.users.create_index.side_effect = OperationFailure("Duplicate email", code=11000)
    with pytest.raises(OperationFailure) as error:
        await create_indexes(db)
    assert error.value.code == 11000
