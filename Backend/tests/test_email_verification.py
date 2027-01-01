import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock

import mongomock
import pytest
from bson import ObjectId
from pydantic import SecretStr

from app.models.auth_base import utc_now
from app.models.user import UserModel
from app.services.email_verification import EmailVerificationService

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def setup():
    users = mongomock.MongoClient().db.users
    user = UserModel(full_name="Demo", email="demo@example.com", password_hash="test-hash")
    users.insert_one(user.to_document())
    adapter = MagicMock()
    adapter.find_one = AsyncMock(side_effect=users.find_one)
    adapter.update_one = AsyncMock(side_effect=users.update_one)
    service = EmailVerificationService({"users": adapter})
    return service, users, user, AsyncMock()


async def issue(service, user, deliver):
    await service.request_verification(" DEMO@EXAMPLE.COM ", deliver)
    address, token = deliver.await_args.args
    assert address == user.email
    return token


async def test_storage_and_activation(setup):
    service, users, user, deliver = setup
    token = await issue(service, user, deliver)
    doc = users.find_one()
    pending = doc["email_verification"]
    assert token.get_secret_value() not in str(doc)
    assert len(pending["digest"]) == 64
    model = UserModel.model_validate(doc)
    assert "email_verification" not in model.model_dump()
    assert pending["digest"] not in repr(model)
    remaining = model.email_verification.expires_at - utc_now()
    assert timedelta(minutes=29) < remaining <= timedelta(minutes=30)
    assert await service.confirm(token)
    assert users.find_one()["is_verified"] is True
    assert "email_verification" not in users.find_one()
    assert not await service.confirm(token)


async def test_resend(setup):
    service, _, user, deliver = setup
    old = await issue(service, user, deliver)
    current = await issue(service, user, deliver)
    assert old != current
    assert not await service.confirm(old)
    assert await service.confirm(current)


@pytest.mark.parametrize("field,value", [
    ("is_active", False), ("is_verified", True), ("email", "changed@example.com"),
    ("email_verification.expires_at", utc_now() - timedelta(minutes=1)),
])
async def test_state_changed(setup, field, value):
    service, users, user, deliver = setup
    token = await issue(service, user, deliver)
    users.update_one({}, {"$set": {field: value}})
    assert not await service.confirm(token)


@pytest.mark.parametrize("case", ["unknown", "disabled", "verified"])
async def test_no_delivery(setup, case):
    service, users, user, deliver = setup
    if case == "unknown":
        users.delete_one({})
    else:
        users.update_one({}, {"$set": {"is_active": False} if case == "disabled"
                              else {"is_verified": True}})
    assert await service.request_verification(user.email, deliver) is None
    deliver.assert_not_awaited()


async def test_tampered(setup):
    service, _, user, deliver = setup
    token = await issue(service, user, deliver)
    for value in ["", "bad", token.get_secret_value() + " ", f"ev1.{user.id}." + "0"*64,
                  token.get_secret_value().replace(str(user.id), str(ObjectId()))]:
        assert not await service.confirm(SecretStr(value))
    assert await service.confirm(token)


async def test_one_winner(setup):
    service, _, user, deliver = setup
    token = await issue(service, user, deliver)
    results = await asyncio.gather(service.confirm(token), service.confirm(token))
    assert sorted(results) == [False, True]


async def test_delivery_failure_can_retry(setup):
    service, users, user, deliver = setup
    deliver.side_effect = RuntimeError("Mail failed")
    with pytest.raises(RuntimeError):
        await service.request_verification(user.email, deliver)
    assert not users.find_one()["is_verified"]
    deliver.side_effect = None
    assert await service.confirm(await issue(service, user, deliver))


async def test_login_before_and_after_confirmation(setup, monkeypatch):
    import secrets
    from app.core.passwords import hash_password
    from app.schemas.auth import LoginRequest
    from app.services.auth_service import AuthService, InvalidCredentials

    service, users, user, deliver = setup
    monkeypatch.setenv("SALES_JWT_KEY", secrets.token_hex(32))
    login = LoginRequest(email=user.email, password="test-only login phrase")
    encoded = await hash_password(login.password)
    users.update_one({}, {"$set": {"password_hash": encoded.get_secret_value()}})
    db = MagicMock()
    sessions = AsyncMock()
    sessions.insert_one.return_value = MagicMock(acknowledged=True)
    db.__getitem__.side_effect = {
        "users": service.users.collection, "sessions": sessions,
        "organizations": MagicMock(), "memberships": MagicMock(),
    }.__getitem__
    auth = AuthService(db)
    token = await issue(service, user, deliver)
    with pytest.raises(InvalidCredentials):
        await auth.login(login)
    sessions.insert_one.assert_not_awaited()
    assert await service.confirm(token)
    assert (await auth.login(login)).tokens.access_token
    sessions.insert_one.assert_awaited_once()
