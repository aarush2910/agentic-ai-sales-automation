from datetime import datetime, timezone

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase

from app.models.lead import LeadModel
from app.schemas.lead import LeadUpdate
from app.utils.email import normalize_email
from pymongo.errors import DuplicateKeyError
from app.core.exceptions import ConflictException

class LeadRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.collection: AsyncCollection = db["leads"]

    @staticmethod
    def _active_filter(organization_id: ObjectId) -> dict:
        return {"organization_id": organization_id, "is_deleted": False}

    async def create(self, lead: LeadModel) -> LeadModel:
        document = lead.to_document()

        try:
            await self.collection.insert_one(document)

        except DuplicateKeyError as exc:
            raise ConflictException(
                "Lead with duplicate unique details already exists"
            ) from exc

        return lead

    async def get_by_email(
        self, organization_id: ObjectId, email: str
    ) -> LeadModel | None:
        document = await self.collection.find_one(
            {**self._active_filter(organization_id), "email": normalize_email(email)}
        )
        if document is None:
            return None
        return LeadModel.model_validate(document)

    async def get_by_id(
        self, organization_id: ObjectId, lead_id: ObjectId
    ) -> LeadModel | None:
        document = await self.collection.find_one(
            {**self._active_filter(organization_id), "_id": lead_id}
        )
        if document is None:
            return None
        return LeadModel.model_validate(document)

    async def get_all(
        self, organization_id: ObjectId, skip: int = 0, limit: int = 20
    ) -> list[LeadModel]:
        cursor = (
            self.collection.find(self._active_filter(organization_id))
            .sort("_id", -1)
            .skip(skip)
            .limit(limit)
        )
        return [LeadModel.model_validate(document) async for document in cursor]

    async def count(self, organization_id: ObjectId) -> int:
        return await self.collection.count_documents(
            self._active_filter(organization_id)
        )

    async def update(
        self, organization_id: ObjectId, lead_id: ObjectId, data: LeadUpdate
    ) -> LeadModel | None:
        updates = data.model_dump(exclude_unset=True)
        if not updates:
            return await self.get_by_id(organization_id, lead_id)

        updates["updated_at"] = datetime.now(timezone.utc)
        document = await self.collection.find_one_and_update(
            {**self._active_filter(organization_id), "_id": lead_id},
            {"$set": updates},
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            return None
        return LeadModel.model_validate(document)

    async def soft_delete(self, organization_id: ObjectId, lead_id: ObjectId) -> bool:
        now = datetime.now(timezone.utc)
        result = await self.collection.update_one(
            {**self._active_filter(organization_id), "_id": lead_id},
            {"$set": {"is_deleted": True, "deleted_at": now, "updated_at": now}},
        )
        return result.modified_count == 1
