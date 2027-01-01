"""One outstanding verification challenge per account. No raw token in MongoDB."""
import re
import secrets
from collections.abc import Awaitable, Callable
from datetime import timedelta
from hashlib import sha256

from bson import ObjectId
from pydantic import SecretStr
from pymongo.asynchronous.database import AsyncDatabase

from app.models.auth_base import utc_now
from app.repositories.user_repository import UserRepository

LIFETIME = timedelta(minutes=30)
_FORMAT = re.compile(r"ev1\.([a-f0-9]{24})\.[a-f0-9]{64}")
Delivery = Callable[[str, SecretStr], Awaitable[None]]


def _digest(token: SecretStr) -> str:
    return sha256(token.get_secret_value().encode("ascii")).hexdigest()


class EmailVerificationService:
    def __init__(self, db: AsyncDatabase) -> None:
        self.users = UserRepository(db)

    async def request_verification(self, email: str, deliver: Delivery) -> None:
        """Call after signup commit or a rate-limited resend. Use a trusted mail adapter."""
        user = await self.users.get_by_email(email)
        if user is None or not user.is_active or user.is_verified:
            return
        token = SecretStr(f"ev1.{user.id}.{secrets.token_hex(32)}")
        now = utc_now()
        result = await self.users.collection.update_one(
            {"_id": user.id, "email": user.email, "is_active": True, "is_verified": False},
            {"$set": {
                "email_verification": {
                    "email": user.email, "digest": _digest(token), "expires_at": now + LIFETIME
                },
                "updated_at": now,
            }},
        )
        if result.modified_count == 1:
            await deliver(user.email, token)

    async def confirm(self, token: SecretStr) -> bool:
        """Atomically verify the current email and consume the challenge once."""
        match = _FORMAT.fullmatch(token.get_secret_value())
        if not match:
            return False
        now = utc_now()
        result = await self.users.collection.update_one(
            {
                "_id": ObjectId(match.group(1)),
                "is_active": True,
                "is_verified": False,
                "email_verification.digest": _digest(token),
                "email_verification.expires_at": {"$gt": now},
                "$expr": {"$eq": ["$email", "$email_verification.email"]},
            },
            {
                "$set": {"is_verified": True, "updated_at": now},
                "$unset": {"email_verification": ""},
            },
        )
        return result.modified_count == 1
