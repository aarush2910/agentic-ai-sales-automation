"""Internal identity lookups. Organization authorization belongs to membership checks."""
from argon2 import Type, extract_parameters
from argon2.exceptions import InvalidHashError
from bson import ObjectId
from pydantic import SecretStr
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.models.auth_base import utc_now
from app.models.user import UserModel
from app.utils.email import normalize_email


class DuplicateEmailError(Exception):
    """Internal conflict. The auth service decides the public response."""


def _encoded_hash(value: SecretStr) -> str:
    """Guard against accidentally writing a plaintext password."""
    encoded = value.get_secret_value()
    try:
        if extract_parameters(encoded).type == Type.ID:
            return encoded
    except (InvalidHashError, ValueError):
        pass
    raise ValueError("Expected an Argon2id password hash")


class UserRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.collection = db["users"]

    async def create(
        self, user: UserModel, *, session: AsyncClientSession | None = None
    ) -> UserModel:
        _encoded_hash(user.password_hash)
        try:
            options = {} if session is None else {"session": session}
            result = await self.collection.insert_one(user.to_document(), **options)
        except DuplicateKeyError as exc:
            if (exc.details or {}).get("keyPattern") == {"email": 1}:
                raise DuplicateEmailError("Email conflict") from None
            raise
        if not result.acknowledged:
            raise RuntimeError("User insert was not acknowledged")
        return user

    async def _find(self, query: dict) -> UserModel | None:
        document = await self.collection.find_one(query)
        return UserModel.model_validate(document) if document is not None else None

    async def get_by_email(self, email: str) -> UserModel | None:
        """Includes disabled accounts. Check is_active before login."""
        return await self._find({"email": normalize_email(email)})

    async def get_by_id(self, user_id: ObjectId) -> UserModel | None:
        return await self._find({"_id": user_id})

    async def get_active_by_id(self, user_id: ObjectId) -> UserModel | None:
        return await self._find({"_id": user_id, "is_active": True})

    async def rehash_if_current(
        self, user_id: ObjectId, expected_hash: SecretStr, replacement: SecretStr
    ) -> bool:
        """Use after successful verification only. A concurrent password reset wins."""
        result = await self.collection.update_one(
            {
                "_id": user_id,
                "is_active": True,
                "password_hash": expected_hash.get_secret_value(),
            },
            {"$set": {"password_hash": _encoded_hash(replacement), "updated_at": utc_now()}},
        )
        return result.matched_count == 1
