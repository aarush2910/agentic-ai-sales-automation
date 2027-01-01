"""Only trusted service code should choose roles or authorize membership changes."""
from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.models.auth_base import utc_now
from app.models.membership import MembershipModel, MembershipRole


class DuplicateMembershipError(Exception):
    """An active or inactive membership already exists for the pair."""


class MembershipRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.collection = db["memberships"]

    async def create(
        self, membership: MembershipModel, *, session: AsyncClientSession | None = None
    ) -> MembershipModel:
        try:
            result = await self.collection.insert_one(
                membership.to_document(), session=session
            )
        except DuplicateKeyError as exc:
            if (exc.details or {}).get("keyPattern") == {"user_id": 1, "organization_id": 1}:
                raise DuplicateMembershipError("Membership already exists") from None
            raise
        if not result.acknowledged:
            raise RuntimeError("Membership insert was not acknowledged")
        return membership

    async def get_active(
        self, *, user_id: ObjectId, organization_id: ObjectId
    ) -> MembershipModel | None:
        doc = await self.collection.find_one({
            "user_id": user_id, "organization_id": organization_id, "is_active": True
        })
        return MembershipModel.model_validate(doc) if doc is not None else None

    async def reactivate_as_member(
        self, *, user_id: ObjectId, organization_id: ObjectId
    ) -> MembershipModel | None:
        """Call only after rejoin approval. Never restore elevated roles implicitly."""
        doc = await self.collection.find_one_and_update(
            {"user_id": user_id, "organization_id": organization_id, "is_active": False},
            {"$set": {
                "is_active": True, "role": MembershipRole.MEMBER.value, "joined_at": utc_now()
            }},
            return_document=ReturnDocument.AFTER,
        )
        return MembershipModel.model_validate(doc) if doc is not None else None
