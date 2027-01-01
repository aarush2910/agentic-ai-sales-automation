"""Organization persistence. A successful lookup alone grants no access."""
from bson import ObjectId
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.models.organization import OrganizationModel


class DuplicateSlugError(Exception):
    """The chosen organization slug is already in use."""


class OrganizationRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.collection = db["organizations"]

    async def create(
        self, organization: OrganizationModel, *, session: AsyncClientSession | None = None
    ) -> OrganizationModel:
        try:
            result = await self.collection.insert_one(
                organization.to_document(), session=session
            )
        except DuplicateKeyError as exc:
            if (exc.details or {}).get("keyPattern") == {"slug": 1}:
                raise DuplicateSlugError("Organization slug unavailable") from None
            raise
        if not result.acknowledged:
            raise RuntimeError("Organization insert was not acknowledged")
        return organization

    async def get_active_by_id(self, organization_id: ObjectId) -> OrganizationModel | None:
        doc = await self.collection.find_one({"_id": organization_id, "is_active": True})
        return OrganizationModel.model_validate(doc) if doc is not None else None

    async def get_active_by_slug(self, slug: str) -> OrganizationModel | None:
        doc = await self.collection.find_one({"slug": slug.strip().lower(), "is_active": True})
        return OrganizationModel.model_validate(doc) if doc is not None else None
