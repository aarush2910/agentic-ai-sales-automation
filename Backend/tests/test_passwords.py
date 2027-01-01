import pytest
from argon2 import PasswordHasher
from pydantic import SecretStr

from app.core.passwords import hash_password, verify_and_rehash
from app.models.user import UserModel
from app.schemas.auth import LoginRequest, RegisterRequest

pytestmark = pytest.mark.anyio
PASSWORD = SecretStr("  demo phrase for testing  ")


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_random_salt():
    first = await hash_password(PASSWORD)
    second = await hash_password(PASSWORD)
    assert first.get_secret_value().startswith("$argon2id$")
    assert first != second


async def test_registration_to_login():
    request = RegisterRequest(full_name="Test User", email="test@example.com", password=PASSWORD)
    user = UserModel(**request.model_dump(), password_hash=await hash_password(request.password))
    document = user.to_document()
    assert "password" not in document
    assert "password_hash" not in user.model_dump()
    assert document["password_hash"] != PASSWORD.get_secret_value()
    saved = UserModel.model_validate(document)
    login = LoginRequest(email=user.email, password=PASSWORD)
    assert await verify_and_rehash(login.password, saved.password_hash) == (True, None)


async def test_whitespace_matters():
    stored = await hash_password(PASSWORD)
    trimmed = SecretStr(PASSWORD.get_secret_value().strip())
    assert await verify_and_rehash(trimmed, stored) == (False, None)


@pytest.mark.parametrize("encoded", ["", "invalid", "$argon2id$broken"])
async def test_malformed_hash(encoded):
    assert await verify_and_rehash(PASSWORD, SecretStr(encoded)) == (False, None)


async def test_upgrade_only_after_success():
    old = SecretStr(PasswordHasher(salt_len=24).hash(PASSWORD.get_secret_value()))
    assert await verify_and_rehash(SecretStr("wrong"), old) == (False, None)
    valid, replacement = await verify_and_rehash(PASSWORD, old)
    assert valid and replacement is not None and replacement != old
    assert await verify_and_rehash(PASSWORD, replacement) == (True, None)
