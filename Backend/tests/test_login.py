import secrets
from unittest.mock import AsyncMock, MagicMock

import pytest
from argon2 import PasswordHasher
from pymongo.errors import ConnectionFailure

from app.core.access_tokens import verify_access_token
from app.core.refresh_tokens import verify_refresh_token
from app.models.session import SessionModel
from app.models.user import UserModel
from app.schemas.auth import LoginRequest
from app.services.auth_service import AuthService, InvalidCredentials

pytestmark = pytest.mark.anyio
PASSWORD = "test-only login password"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def encoded():
    return PasswordHasher().hash(PASSWORD)


@pytest.fixture
def setup(monkeypatch, encoded):
    monkeypatch.setenv("SALES_JWT_KEY", secrets.token_hex(32))
    user = UserModel(full_name="Test User", email="test@example.com",
                     password_hash=encoded, is_verified=True)
    db = MagicMock()
    collections = {k: AsyncMock() for k in ("users", "organizations", "memberships", "sessions")}
    db.__getitem__.side_effect = collections.__getitem__
    users, sessions = collections["users"], collections["sessions"]
    users.find_one.return_value = user.to_document()
    sessions.insert_one.return_value = MagicMock(acknowledged=True)
    sessions.update_one.return_value = MagicMock(modified_count=1)
    request = LoginRequest(email="TEST@example.com", password=PASSWORD)
    return AuthService(db), request, user, users, sessions


async def test_login_round_trip(setup):
    service, request, user, users, sessions = setup
    result = await service.login(request)
    assert users.find_one.await_args_list[0].args[0] == {"email": user.email}
    assert users.find_one.await_args.args[0] == {"_id": user.id, "is_active": True}
    sessions.insert_one.assert_awaited_once()
    doc = sessions.insert_one.await_args.args[0]
    session = SessionModel.model_validate(doc)
    identity = verify_access_token(result.tokens.access_token)
    assert identity.user_id == session.user_id == user.id
    assert identity.session_id == session.id
    assert verify_refresh_token(result.refresh_token, session)
    assert result.refresh_token.get_secret_value() not in str(doc)
    assert set(result.model_dump()) == {"tokens"}
    assert result.tokens.access_token not in repr(result)
    assert result.tokens.expires_in == 900
    users.update_one.assert_not_awaited()


@pytest.mark.parametrize("case", ["unknown", "wrong", "disabled", "unverified", "invalid_hash"])
async def test_generic_failure(setup, case):
    service, request, user, users, sessions = setup
    if case == "unknown":
        users.find_one.return_value = None
    elif case == "wrong":
        request = LoginRequest(email=user.email, password="wrong")
    elif case == "disabled":
        users.find_one.return_value["is_active"] = False
    elif case == "unverified":
        users.find_one.return_value["is_verified"] = False
    else:
        users.find_one.return_value["password_hash"] = "broken"
    with pytest.raises(InvalidCredentials, match="^Invalid email or password$"):
        await service.login(request)
    sessions.insert_one.assert_not_awaited()
    users.update_one.assert_not_awaited()


@pytest.mark.parametrize("case", ["reset", "disabled", "unverified"])
async def test_changed_during_verification(setup, case):
    service, request, user, users, sessions = setup
    latest = user.to_document()
    if case == "reset":
        latest["password_hash"] = "changed"
    elif case == "disabled":
        latest = None
    else:
        latest["is_verified"] = False
    users.find_one.side_effect = [user.to_document(), latest]
    with pytest.raises(InvalidCredentials):
        await service.login(request)
    sessions.insert_one.assert_not_awaited()


@pytest.mark.parametrize("matched", [True, False])
async def test_rehash(setup, matched):
    service, request, user, users, sessions = setup
    old = PasswordHasher(salt_len=24).hash(PASSWORD)
    users.find_one.return_value["password_hash"] = old

    async def update(query, change):
        assert query["password_hash"] == old
        if matched:
            users.find_one.return_value.update(change["$set"])
        return MagicMock(matched_count=int(matched))

    users.update_one.side_effect = update
    if matched:
        await service.login(request)
        assert users.find_one.return_value["password_hash"] != old
        sessions.insert_one.assert_awaited_once()
    else:
        with pytest.raises(InvalidCredentials):
            await service.login(request)
        sessions.insert_one.assert_not_awaited()


async def test_signing_failure_revokes_session(setup, monkeypatch):
    service, request, user, _, sessions = setup
    monkeypatch.delenv("SALES_JWT_KEY")
    with pytest.raises(RuntimeError, match="SALES_JWT_KEY"):
        await service.login(request)
    sid = sessions.insert_one.await_args.args[0]["_id"]
    sessions.update_one.assert_awaited_once_with(
        {"_id": sid, "user_id": user.id, "is_revoked": False},
        {"$set": {"is_revoked": True}},
    )


async def test_database_failure(setup):
    service, request, _, _, sessions = setup
    sessions.insert_one.side_effect = ConnectionFailure()
    with pytest.raises(ConnectionFailure):
        await service.login(request)
