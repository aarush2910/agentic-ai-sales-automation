from unittest.mock import AsyncMock, MagicMock

import pytest
from argon2 import PasswordHasher
from pydantic import SecretStr
from pymongo.errors import ConnectionFailure, DuplicateKeyError

from app.core.passwords import verify_and_rehash
from app.models.user import UserModel
from app.repositories.user_repository import DuplicateEmailError, UserRepository

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def user():
    return UserModel(
        full_name="Test User", email="TEST@Example.com",
        password_hash=PasswordHasher(salt_len=24).hash("test-only passphrase"),
    )


@pytest.fixture
def repo():
    collection = AsyncMock()
    collection.insert_one.return_value = MagicMock(acknowledged=True)
    return UserRepository({"users": collection})


async def test_insert(repo, user):
    assert await repo.create(user) == user
    repo.collection.insert_one.assert_awaited_once_with(user.to_document())
    doc = repo.collection.insert_one.await_args.args[0]
    assert doc["email"] == "test@example.com"
    assert doc["password_hash"].startswith("$argon2id$")
    assert "password_hash" not in user.model_dump()


async def test_plaintext_rejected(repo, user):
    bad = user.model_copy(update={"password_hash": SecretStr("raw password")})
    with pytest.raises(ValueError):
        await repo.create(bad)
    repo.collection.insert_one.assert_not_awaited()


async def test_duplicate_email(repo, user):
    repo.collection.insert_one.side_effect = DuplicateKeyError(
        "duplicate", 11000, {"keyPattern": {"email": 1}}
    )
    with pytest.raises(DuplicateEmailError):
        await repo.create(user)


async def test_other_duplicate(repo, user):
    repo.collection.insert_one.side_effect = DuplicateKeyError(
        "duplicate", 11000, {"keyPattern": {"_id": 1}}
    )
    with pytest.raises(DuplicateKeyError):
        await repo.create(user)


async def test_unacknowledged(repo, user):
    repo.collection.insert_one.return_value.acknowledged = False
    with pytest.raises(RuntimeError):
        await repo.create(user)


async def test_normalized_lookup(repo, user):
    repo.collection.find_one.return_value = user.to_document()
    assert await repo.get_by_email(" TEST@EXAMPLE.COM  ") == user
    repo.collection.find_one.assert_awaited_once_with({"email": "test@example.com"})


async def test_missing(repo):
    repo.collection.find_one.return_value = None
    assert await repo.get_by_email("missing@example.com") is None


async def test_lookup_by_id(repo, user):
    repo.collection.find_one.return_value = user.to_document()
    assert await repo.get_by_id(user.id) == user
    repo.collection.find_one.assert_awaited_once_with({"_id": user.id})


async def test_active_filter(repo, user):
    repo.collection.find_one.return_value = None
    assert await repo.get_active_by_id(user.id) is None
    repo.collection.find_one.assert_awaited_once_with({"_id": user.id, "is_active": True})


async def test_outage(repo):
    repo.collection.find_one.side_effect = ConnectionFailure()
    with pytest.raises(ConnectionFailure):
        await repo.get_by_email("test@example.com")


@pytest.mark.parametrize("matched", [0, 1])
async def test_conditional_rehash(repo, user, matched):
    valid, new = await verify_and_rehash(SecretStr("test-only passphrase"), user.password_hash)
    assert valid and new is not None
    update = repo.collection.update_one
    update.return_value = MagicMock(matched_count=matched)
    assert await repo.rehash_if_current(user.id, user.password_hash, new) is bool(matched)
    query, change = update.await_args.args
    assert query == {
        "_id": user.id, "is_active": True,
        "password_hash": user.password_hash.get_secret_value(),
    }
    assert change["$set"]["password_hash"] == new.get_secret_value()
    assert change["$set"]["updated_at"].tzinfo is not None


async def test_no_plaintext_rehash(repo, user):
    with pytest.raises(ValueError):
        await repo.rehash_if_current(user.id, user.password_hash, SecretStr("plain"))
    repo.collection.update_one.assert_not_awaited()
