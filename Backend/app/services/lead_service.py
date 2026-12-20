from app.repositories.lead_repository import LeadRepository
from bson import ObjectId

from app.models.lead import LeadModel
from app.schemas.lead import LeadCreate
from app.repositories.lead_repository import LeadRepository
from app.utils.object_id import parse_object_id
from app.core.exceptions import NotFoundException
import asyncio
import math
from app.schemas.lead import LeadCreate, LeadUpdate

from app.core.exceptions import BadRequestException

class LeadService:

    def __init__(self, repository: LeadRepository) -> None:
        self.repository = repository
    
    async def create_lead(
        self,
        organization_id: ObjectId,
        data: LeadCreate
    ) -> LeadModel:

        lead = LeadModel(
            organization_id=organization_id,
            **data.model_dump()
        )

        return await self.repository.create(lead)
    
    
    async def get_lead_by_id(
        self,
        organization_id: ObjectId,
        lead_id: str
    ) -> LeadModel:

        object_id = parse_object_id(lead_id, "Lead ID")

        lead = await self.repository.get_by_id(
            organization_id,
            object_id
        )

        if lead is None:
            raise NotFoundException("Lead not found")

        return lead

    async def get_leads(
        self,
        organization_id: ObjectId,
        page: int = 1,
        limit: int = 20
    ) -> dict:

        if page < 1:
            raise BadRequestException("Page must be at least 1")

        if not 1 <= limit <= 100:
            raise BadRequestException(
                "Limit must be between 1 and 100"
            )

        skip = (page - 1) * limit

        leads, total = await asyncio.gather(
            self.repository.get_all(
                organization_id,
                skip=skip,
                limit=limit
            ),
            self.repository.count(organization_id)
        )

        return {
            "items": leads,
            "total": total,
            "page": page,
            "limit": limit,
            "total_pages": math.ceil(total / limit)
        }

    async def update_lead(
        self,
        organization_id: ObjectId,
        lead_id: str,
        data: LeadUpdate
    ) -> LeadModel:

        object_id = parse_object_id(lead_id, "Lead ID")

        if not data.model_fields_set:
            raise BadRequestException(
                "At least one field must be provided for update"
            )

        lead = await self.repository.update(
            organization_id,
            object_id,
            data
        )

        if lead is None:
            raise NotFoundException("Lead not found")

        return lead
        
    async def delete_lead(
        self,
        organization_id: ObjectId,
        lead_id: str
    ) -> None:

        object_id = parse_object_id(lead_id, "Lead ID")

        deleted = await self.repository.soft_delete(
            organization_id,
            object_id
        )

        if not deleted:
            raise NotFoundException("Lead not found")