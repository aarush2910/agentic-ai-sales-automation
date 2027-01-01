"""MongoDB session persistence. Caller checks account and membership separately."""
from bson import ObjectId
from pydantic import SecretStr
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.core.refresh_tokens import (
    create_refresh_session, hash_refresh_token, issue_refresh_token, refresh_session_id,
)
from app.models.auth_base import utc_now
from app.models.session import SessionModel


class SessionRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.collection = db["sessions"]

    @staticmethod
    def _active_filter(session_id: ObjectId) -> dict:
        now = utc_now()
        return {
            "_id": session_id,
            "is_revoked": False,
            "created_at": {"$lte": now},
            "expires_at": {"$gt": now},
        }

    async def create(self, user_id: ObjectId) -> tuple[SessionModel, SecretStr]:
        session, token = create_refresh_session(user_id)
        result = await self.collection.insert_one(session.to_document())
        if not result.acknowledged:
            raise RuntimeError("Session write was not acknowledged")
        return session, token

    async def get_active(
        self, session_id: ObjectId, user_id: ObjectId
    ) -> SessionModel | None:
        query = self._active_filter(session_id)
        query["user_id"] = user_id
        document = await self.collection.find_one(query)
        return SessionModel.model_validate(document) if document is not None else None

    async def rotate(
        self, token: SecretStr
    ) -> tuple[SessionModel, SecretStr] | None:
        """Compare and replace in one write. Only the winner receives a credential."""
        session_id = refresh_session_id(token)
        if session_id is None:
            return None

        replacement = issue_refresh_token(session_id)
        query = self._active_filter(session_id)
        query["refresh_token_hash"] = hash_refresh_token(token).get_secret_value()
        new_hash = hash_refresh_token(replacement).get_secret_value()
        document = await self.collection.find_one_and_update(
            query,
            {"$set": {"refresh_token_hash": new_hash}},
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            return None
        session = SessionModel.model_validate(document)
        if not session.is_valid_at(utc_now()):
            return None
        return session, replacement

    async def revoke(self, session_id: ObjectId, user_id: ObjectId) -> bool:
        """Use IDs from authenticated identity. Repeated logout changes nothing."""
        result = await self.collection.update_one(
            {"_id": session_id, "user_id": user_id, "is_revoked": False},
            {"$set": {"is_revoked": True}},
        )
        return result.modified_count == 1

    async def revoke_by_refresh(self, token: SecretStr) -> bool:
        """Only the current refresh credential can revoke its session."""
        session_id = refresh_session_id(token)
        if session_id is None:
            return False
        query = self._active_filter(session_id)
        query["refresh_token_hash"] = hash_refresh_token(token).get_secret_value()
        result = await self.collection.update_one(query, {"$set": {"is_revoked": True}})
        return result.modified_count == 1
