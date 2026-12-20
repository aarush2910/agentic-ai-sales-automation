from typing import Annotated
from fastapi import Request, Depends
from pymongo.asynchronous.database import AsyncDatabase
from app.repositories.lead_repository import LeadRepository
from app.services.lead_service import LeadService
from bson import ObjectId
from fastapi import HTTPException, status
from app.core.config import get_settings


async def get_database(request: Request) -> AsyncDatabase:
    return request.app.state.database


DatabaseDep = Annotated[
    AsyncDatabase, Depends(get_database)
]

def get_lead_repository(db: DatabaseDep) -> LeadRepository:
    return LeadRepository(db)


LeadRepositoryDep = Annotated[
    LeadRepository,
    Depends(get_lead_repository)
]


def get_lead_service(
    repository: LeadRepositoryDep
) -> LeadService:
    return LeadService(repository)


LeadServiceDep = Annotated[
    LeadService,
    Depends(get_lead_service)
]

def get_current_organization_id() -> ObjectId:
    settings = get_settings()

    if not settings.ENABLE_DEV_ORG:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization access disabled"
        )

    organization_id = settings.DEV_ORGANIZATION_ID

    if not organization_id or not ObjectId.is_valid(organization_id):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Invalid organization configuration"
        )

    return ObjectId(organization_id)


CurrentOrganizationDep = Annotated[
    ObjectId,
    Depends(get_current_organization_id)
]