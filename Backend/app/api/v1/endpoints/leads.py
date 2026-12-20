from fastapi import APIRouter, status

from app.api.dependencies import LeadServiceDep
from app.schemas.lead import LeadCreate, LeadResponse
from fastapi import APIRouter, status
from fastapi import APIRouter, Query, status
from fastapi import APIRouter, Query, Response, status
from app.schemas.lead import (
    LeadCreate,
    LeadResponse,
    LeadListResponse
)
from app.schemas.lead import (
    LeadCreate,
    LeadUpdate,
    LeadResponse,
    LeadListResponse
)


router = APIRouter(
    prefix="/leads",
    tags=["Leads"]
)

from app.api.dependencies import (
    LeadServiceDep,
    CurrentOrganizationDep
)
from app.schemas.lead import LeadCreate, LeadResponse


router = APIRouter(
    prefix="/leads",
    tags=["Leads"]
)


@router.post(
    "",
    response_model=LeadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new lead"
)
async def create_lead(
    data: LeadCreate,
    service: LeadServiceDep,
    organization_id: CurrentOrganizationDep
) -> LeadResponse:

    lead = await service.create_lead(
        organization_id,
        data
    )

    return LeadResponse.model_validate(lead)

@router.get(
    "",
    response_model=LeadListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get all leads"
)
async def get_leads(
    service: LeadServiceDep,
    organization_id: CurrentOrganizationDep,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100)
) -> LeadListResponse:

    result = await service.get_leads(
        organization_id=organization_id,
        page=page,
        limit=limit
    )

    return LeadListResponse.model_validate(result)

@router.get(
    "/{lead_id}",
    response_model=LeadResponse,
    status_code=status.HTTP_200_OK,
    summary="Get lead by ID"
)
async def get_lead_by_id(
    lead_id: str,
    service: LeadServiceDep,
    organization_id: CurrentOrganizationDep
) -> LeadResponse:

    lead = await service.get_lead_by_id(
        organization_id=organization_id,
        lead_id=lead_id
    )

    return LeadResponse.model_validate(lead)

@router.patch(
    "/{lead_id}",
    response_model=LeadResponse,
    status_code=status.HTTP_200_OK,
    summary="Update existing lead"
)
async def update_lead(
    lead_id: str,
    data: LeadUpdate,
    service: LeadServiceDep,
    organization_id: CurrentOrganizationDep
) -> LeadResponse:

    lead = await service.update_lead(
        organization_id=organization_id,
        lead_id=lead_id,
        data=data
    )

    return LeadResponse.model_validate(lead)

@router.delete(
    "/{lead_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a lead"
)
async def delete_lead(
    lead_id: str,
    service: LeadServiceDep,
    organization_id: CurrentOrganizationDep
) -> Response:

    await service.delete_lead(
        organization_id=organization_id,
        lead_id=lead_id
    )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )