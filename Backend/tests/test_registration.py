from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import ValidationError
from pymongo.errors import ConnectionFailure, DuplicateKeyError

from app.core.passwords import verify_and_rehash
from app.models.user import UserModel
from app.schemas.auth import OrganizationCreate, RegisterRequest
from app.services.auth_service import AuthService, RegistrationConflict

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def registration():
    return RegisterRequest(
        full_name="  Demo User  ", email="DEMO@Example.com", password="sample login phrase 123"
    ), OrganizationCreate(name="Example Team", slug="example-team")


@pytest.fixture
def setup():
    db = MagicMock()
    tables = {name: AsyncMock() for name in ("users", "organizations", "memberships")}
    for table in tables.values():
        table.insert_one.return_value = MagicMock(acknowledged=True)
    db.__getitem__.side_effect = tables.__getitem__
    session = db.client.start_session.return_value
    session.__aenter__.return_value = session

    async def run(callback, **kwargs):
        assert kwargs["write_concern"].document == {"w": "majority"}
        await callback(session)

    session.with_transaction = AsyncMock(side_effect=run)
    return AuthService(db), session, tables


async def test_registration(setup, registration):
    service, session, tables = setup
    result = await service.register(*registration)
    session.with_transaction.assert_awaited_once()
    for table in tables.values():
        table.insert_one.assert_awaited_once()
        assert table.insert_one.await_args.kwargs == {"session": session}
    user, org, owner = [t.insert_one.await_args.args[0] for t in tables.values()]
    assert owner["user_id"] == user["_id"]
    assert owner["organization_id"] == org["_id"]
    assert owner["role"] == "owner"
    assert result.user.id == str(user["_id"])
    assert result.organization.id == str(org["_id"])
    assert result.user.email == "demo@example.com"
    assert result.user.full_name == "Demo User"
    assert not result.user.is_verified
    assert "password" not in result.model_dump_json()
    assert "password" not in user
    assert await verify_and_rehash(
        registration[0].password, UserModel.model_validate(user).password_hash
    ) == (True, None)


@pytest.mark.parametrize("table,key", [("users", "email"), ("organizations", "slug")])
async def test_conflict(setup, registration, table, key):
    service, session, tables = setup
    tables[table].insert_one.side_effect = DuplicateKeyError(
        "duplicate", 11000, {"keyPattern": {key: 1}}
    )
    with pytest.raises(RegistrationConflict) as exc:
        await service.register(*registration)
    assert str(exc.value) == "Registration could not be completed"
    tables["memberships"].insert_one.assert_not_awaited()
    session.__aexit__.assert_awaited_once()


async def test_membership_error_escapes_callback(setup, registration):
    service, session, tables = setup
    tables["memberships"].insert_one.side_effect = ConnectionFailure()
    with pytest.raises(ConnectionFailure):
        await service.register(*registration)
    assert session.__aexit__.await_args.args[0] is ConnectionFailure


async def test_commit_failure_no_success(setup, registration):
    service, session, _ = setup

    async def fail_commit(callback, **kwargs):
        await callback(session)
        raise ConnectionFailure()

    session.with_transaction.side_effect = fail_commit
    with pytest.raises(ConnectionFailure):
        await service.register(*registration)


async def test_retry_reuses_documents(setup, registration):
    service, session, tables = setup

    async def retry(callback, **kwargs):
        await callback(session)
        await callback(session)

    session.with_transaction.side_effect = retry
    await service.register(*registration)
    for table in tables.values():
        first, second = table.insert_one.await_args_list
        assert first == second


@pytest.mark.parametrize("field", ["role", "is_verified", "organization_id"])
async def test_reject_privileged_fields(field):
    with pytest.raises(ValidationError) as exc:
        RegisterRequest(full_name="Demo", email="demo@example.com",
                        password="sample login phrase 123", **{field: "owner"})
    assert exc.value.errors()[0]["type"] == "extra_forbidden"
