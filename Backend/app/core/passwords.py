"""Password storage for async services. Only verify hashes read from the database."""
from anyio import CapacityLimiter, to_thread
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from pydantic import SecretStr

_hasher = PasswordHasher(type=Type.ID)
# Limit concurrent memory-intensive jobs per worker process.
_jobs = CapacityLimiter(2)


def _hash(password: SecretStr) -> SecretStr:
    return SecretStr(_hasher.hash(password.get_secret_value()))


async def hash_password(password: SecretStr) -> SecretStr:
    """Create a fresh salted Argon2id hash for registration or password reset."""
    return await to_thread.run_sync(_hash, password, limiter=_jobs)


def _verify(password: SecretStr, stored_hash: SecretStr) -> tuple[bool, SecretStr | None]:
    encoded = stored_hash.get_secret_value()
    try:
        _hasher.verify(encoded, password.get_secret_value())
    except (InvalidHashError, VerificationError):
        return False, None

    if _hasher.check_needs_rehash(encoded):
        return True, _hash(password)
    return True, None


async def verify_and_rehash(
    password: SecretStr, stored_hash: SecretStr
) -> tuple[bool, SecretStr | None]:
    """Return (valid, optional replacement). Persist only if the old hash still matches."""
    return await to_thread.run_sync(_verify, password, stored_hash, limiter=_jobs)
