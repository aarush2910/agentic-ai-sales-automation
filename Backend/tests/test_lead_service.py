import pytest
from unittest.mock import AsyncMock
from bson import ObjectId

from app.models.lead import LeadModel
from app.schemas.lead import LeadCreate, LeadUpdate
from app.services.lead_service import LeadService
from app.repositories.lead_repository import LeadRepository
from app.core.exceptions import (
    BadRequestException,
    NotFoundException,
    ConflictException
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def organization_id():
    return ObjectId()


@pytest.fixture
def mock_repository():
    return AsyncMock(spec=LeadRepository)


@pytest.fixture
def service(mock_repository):
    return LeadService(mock_repository)


@pytest.fixture
def sample_lead(organization_id):
    return LeadModel(
        organization_id=organization_id,
        company_name="Test Company",
        email="buyer@example.com"
    )
@pytest.mark.anyio
async def test_create_lead_success(
    service,
    mock_repository,
    organization_id,
    sample_lead
):
    data = LeadCreate(
        company_name="Test Company",
        email="BUYER@EXAMPLE.COM"
    )

    mock_repository.create.return_value = sample_lead

    result = await service.create_lead(
        organization_id,
        data
    )

    mock_repository.create.assert_awaited_once()

    saved_lead = mock_repository.create.await_args.args[0]

    assert isinstance(saved_lead, LeadModel)
    assert saved_lead.organization_id == organization_id
    assert saved_lead.email == "buyer@example.com"
    assert saved_lead.company_name == "Test Company"
    assert result == sample_lead

@pytest.mark.anyio
async def test_create_duplicate_lead(
    service,
    mock_repository,
    organization_id
):
    data = LeadCreate(
        company_name="Test Company",
        email="buyer@example.com"
    )

    mock_repository.create.side_effect = ConflictException(
        "Lead already exists"
    )

    with pytest.raises(ConflictException):
        await service.create_lead(
            organization_id,
            data
        )

    mock_repository.create.assert_awaited_once()

@pytest.mark.anyio
async def test_get_lead_by_id_success(
    service,
    mock_repository,
    organization_id,
    sample_lead
):
    mock_repository.get_by_id.return_value = sample_lead

    result = await service.get_lead_by_id(
        organization_id,
        str(sample_lead.id)
    )

    mock_repository.get_by_id.assert_awaited_once_with(
        organization_id,
        sample_lead.id
    )

    assert result == sample_lead

@pytest.mark.anyio
async def test_get_lead_invalid_id(
    service,
    mock_repository,
    organization_id
):
    with pytest.raises(BadRequestException):
        await service.get_lead_by_id(
            organization_id,
            "invalid-id"
        )

    mock_repository.get_by_id.assert_not_awaited()

@pytest.mark.anyio
async def test_get_lead_not_found(
    service,
    mock_repository,
    organization_id
):
    lead_id = ObjectId()

    mock_repository.get_by_id.return_value = None

    with pytest.raises(NotFoundException):
        await service.get_lead_by_id(
            organization_id,
            str(lead_id)
        )

    mock_repository.get_by_id.assert_awaited_once_with(
        organization_id,
        lead_id
    )
@pytest.mark.anyio
async def test_get_leads_pagination(
    service,
    mock_repository,
    organization_id,
    sample_lead
):
    mock_repository.get_all.return_value = [sample_lead]
    mock_repository.count.return_value = 21

    result = await service.get_leads(
        organization_id,
        page=3,
        limit=10
    )

    mock_repository.get_all.assert_awaited_once_with(
        organization_id,
        skip=20,
        limit=10
    )

    mock_repository.count.assert_awaited_once_with(
        organization_id
    )

    assert result["items"] == [sample_lead]
    assert result["total"] == 21
    assert result["page"] == 3
    assert result["limit"] == 10
    assert result["total_pages"] == 3

@pytest.mark.anyio
@pytest.mark.parametrize(
    "page, limit",
    [
        (0, 10),
        (-1, 10),
        (1, 0),
        (1, -5),
        (1, 101),
    ],
)
async def test_invalid_pagination(
    service,
    mock_repository,
    organization_id,
    page,
    limit
):
    with pytest.raises(BadRequestException):
        await service.get_leads(
            organization_id,
            page=page,
            limit=limit
        )

    mock_repository.get_all.assert_not_awaited()
    mock_repository.count.assert_not_awaited()

@pytest.mark.anyio
async def test_get_leads_empty(
    service,
    mock_repository,
    organization_id
):
    mock_repository.get_all.return_value = []
    mock_repository.count.return_value = 0

    result = await service.get_leads(organization_id)

    assert result["items"] == []
    assert result["total"] == 0
    assert result["total_pages"] == 0

@pytest.mark.anyio
async def test_update_lead_success(
    service,
    mock_repository,
    organization_id,
    sample_lead
):
    data = LeadUpdate(country="Australia")

    updated_lead = sample_lead.model_copy(
        update={"country": "Australia"}
    )

    mock_repository.update.return_value = updated_lead

    result = await service.update_lead(
        organization_id,
        str(sample_lead.id),
        data
    )

    mock_repository.update.assert_awaited_once_with(
        organization_id,
        sample_lead.id,
        data
    )

    assert result.country == "Australia"
    assert result.email == sample_lead.email

@pytest.mark.anyio
async def test_update_lead_empty_payload(
    service,
    mock_repository,
    organization_id
):
    with pytest.raises(BadRequestException):
        await service.update_lead(
            organization_id,
            str(ObjectId()),
            LeadUpdate()
        )

    mock_repository.update.assert_not_awaited()

@pytest.mark.anyio
async def test_update_lead_invalid_id(
    service,
    mock_repository,
    organization_id
):
    with pytest.raises(BadRequestException):
        await service.update_lead(
            organization_id,
            "invalid-id",
            LeadUpdate(country="India")
        )

    mock_repository.update.assert_not_awaited()

@pytest.mark.anyio
async def test_update_lead_not_found(
    service,
    mock_repository,
    organization_id
):
    lead_id = ObjectId()

    mock_repository.update.return_value = None

    data = LeadUpdate(country="India")

    with pytest.raises(NotFoundException):
        await service.update_lead(
            organization_id,
            str(lead_id),
            data
        )

    mock_repository.update.assert_awaited_once_with(
        organization_id,
        lead_id,
        data
    )

@pytest.mark.anyio
async def test_delete_lead_success(
    service,
    mock_repository,
    organization_id
):
    lead_id = ObjectId()

    mock_repository.soft_delete.return_value = True

    result = await service.delete_lead(
        organization_id,
        str(lead_id)
    )

    mock_repository.soft_delete.assert_awaited_once_with(
        organization_id,
        lead_id
    )

    assert result is None

@pytest.mark.anyio
async def test_delete_lead_invalid_id(
    service,
    mock_repository,
    organization_id
):
    with pytest.raises(BadRequestException):
        await service.delete_lead(
            organization_id,
            "invalid-id"
        )

    mock_repository.soft_delete.assert_not_awaited()

@pytest.mark.anyio
async def test_delete_lead_not_found(
    service,
    mock_repository,
    organization_id
):
    lead_id = ObjectId()

    mock_repository.soft_delete.return_value = False

    with pytest.raises(NotFoundException):
        await service.delete_lead(
            organization_id,
            str(lead_id)
        )

    mock_repository.soft_delete.assert_awaited_once_with(
        organization_id,
        lead_id
    )