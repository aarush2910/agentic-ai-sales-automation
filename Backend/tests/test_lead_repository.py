import pytest
from unittest.mock import AsyncMock, MagicMock
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from app.models.lead import LeadModel
from app.core.exceptions import ConflictException
from app.repositories.lead_repository import LeadRepository
from unittest.mock import ANY
from pymongo import ReturnDocument
from app.schemas.lead import LeadUpdate



@pytest.fixture
def sample_lead():
    return LeadModel(
        organization_id=ObjectId(),
        company_name="Test Company",
        email="buyer@example.com"
    )

@pytest.fixture
def mock_collection():
    collection = MagicMock()

    collection.insert_one = AsyncMock()
    collection.find_one = AsyncMock()
    collection.update_one = AsyncMock()
    collection.find_one_and_update = AsyncMock()
    collection.count_documents = AsyncMock()

    return collection


@pytest.fixture
def repository(mock_collection):
    db = MagicMock()
    db.__getitem__.return_value = mock_collection

    return LeadRepository(db)

@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_create_lead_success(
    repository,
    mock_collection,
    sample_lead
):
    result = await repository.create(sample_lead)

    mock_collection.insert_one.assert_awaited_once_with(
        sample_lead.to_document()
    )

    assert result == sample_lead


@pytest.mark.anyio
async def test_create_duplicate_lead(
    repository,
    mock_collection,
    sample_lead
):
    mock_collection.insert_one.side_effect = DuplicateKeyError(
        "Duplicate email"
    )

    with pytest.raises(ConflictException):
        await repository.create(sample_lead)

@pytest.mark.anyio
async def test_get_by_email_success(
    repository,
    mock_collection,
    sample_lead
):
    mock_collection.find_one.return_value = (
        sample_lead.to_document()
    )

    result = await repository.get_by_email(
        sample_lead.organization_id,
        "  BUYER@EXAMPLE.COM  "
    )

    mock_collection.find_one.assert_awaited_once_with(
        {
            "organization_id": sample_lead.organization_id,
            "is_deleted": False,
            "email": "buyer@example.com"
        }
    )

    assert result == sample_lead
@pytest.mark.anyio
async def test_get_by_email_not_found(
    repository,
    mock_collection
):
    mock_collection.find_one.return_value = None

    result = await repository.get_by_email(
        ObjectId(),
        "unknown@example.com"
    )

    assert result is None


@pytest.mark.anyio
async def test_get_by_id_success(
    repository,
    mock_collection,
    sample_lead
):
    mock_collection.find_one.return_value = (
        sample_lead.to_document()
    )

    result = await repository.get_by_id(
        sample_lead.organization_id,
        sample_lead.id
    )

    mock_collection.find_one.assert_awaited_once_with(
        {
            "_id": sample_lead.id,
            "organization_id": sample_lead.organization_id,
            "is_deleted": False
        }
    )

    assert result == sample_lead


@pytest.mark.anyio
async def test_get_by_id_other_organization(
    repository,
    mock_collection,
    sample_lead
):
    other_organization_id = ObjectId()

    mock_collection.find_one.return_value = None

    result = await repository.get_by_id(
        other_organization_id,
        sample_lead.id
    )

    mock_collection.find_one.assert_awaited_once_with(
        {
            "_id": sample_lead.id,
            "organization_id": other_organization_id,
            "is_deleted": False
        }
    )

    assert result is None


@pytest.mark.anyio
async def test_get_all_leads(
    repository,
    mock_collection,
    sample_lead
):
    cursor = MagicMock()

    cursor.sort.return_value = cursor
    cursor.skip.return_value = cursor
    cursor.limit.return_value = cursor

    cursor.__aiter__.return_value = [
        sample_lead.to_document()
    ]

    mock_collection.find.return_value = cursor

    result = await repository.get_all(
        sample_lead.organization_id,
        skip=10,
        limit=5
    )

    mock_collection.find.assert_called_once_with(
        {
            "organization_id": sample_lead.organization_id,
            "is_deleted": False
        }
    )

    cursor.sort.assert_called_once_with("_id", -1)
    cursor.skip.assert_called_once_with(10)
    cursor.limit.assert_called_once_with(5)

    assert len(result) == 1
    assert result[0] == sample_lead

@pytest.mark.anyio
async def test_count_leads(
    repository,
    mock_collection
):
    organization_id = ObjectId()

    mock_collection.count_documents.return_value = 25

    result = await repository.count(organization_id)

    mock_collection.count_documents.assert_awaited_once_with(
        {
            "organization_id": organization_id,
            "is_deleted": False
        }
    )

    assert result == 25

@pytest.mark.anyio
async def test_get_all_empty(
    repository,
    mock_collection
):
    cursor = MagicMock()

    cursor.sort.return_value = cursor
    cursor.skip.return_value = cursor
    cursor.limit.return_value = cursor

    cursor.__aiter__.return_value = []

    mock_collection.find.return_value = cursor

    result = await repository.get_all(ObjectId())

    assert result == []

@pytest.mark.anyio
async def test_update_lead_success(
    repository,
    mock_collection,
    sample_lead
):
    update_data = LeadUpdate(
        country="Australia"
    )

    updated_document = sample_lead.to_document()
    updated_document["country"] = "Australia"

    mock_collection.find_one_and_update.return_value = (
        updated_document
    )

    result = await repository.update(
        sample_lead.organization_id,
        sample_lead.id,
        update_data
    )

    mock_collection.find_one_and_update.assert_awaited_once_with(
        {
            "_id": sample_lead.id,
            "organization_id": sample_lead.organization_id,
            "is_deleted": False
        },
        {
            "$set": {
                "country": "Australia",
                "updated_at": ANY
            }
        },
        return_document=ReturnDocument.AFTER
    )

    assert result.country == "Australia"
    assert result.email == sample_lead.email

@pytest.mark.anyio
async def test_update_lead_not_found(
    repository,
    mock_collection
):
    mock_collection.find_one_and_update.return_value = None

    result = await repository.update(
        ObjectId(),
        ObjectId(),
        LeadUpdate(country="India")
    )

    assert result is None
@pytest.mark.anyio
async def test_empty_update(
    repository,
    mock_collection,
    sample_lead
):
    mock_collection.find_one.return_value = (
        sample_lead.to_document()
    )

    result = await repository.update(
        sample_lead.organization_id,
        sample_lead.id,
        LeadUpdate()
    )

    mock_collection.find_one_and_update.assert_not_awaited()

    assert result == sample_lead

@pytest.mark.anyio
async def test_soft_delete_success(
    repository,
    mock_collection,
    sample_lead
):
    mock_collection.update_one.return_value.modified_count = 1

    result = await repository.soft_delete(
        sample_lead.organization_id,
        sample_lead.id
    )

    mock_collection.update_one.assert_awaited_once_with(
        {
            "_id": sample_lead.id,
            "organization_id": sample_lead.organization_id,
            "is_deleted": False
        },
        {
            "$set": {
                "is_deleted": True,
                "deleted_at": ANY,
                "updated_at": ANY
            }
        }
    )

    assert result is True

@pytest.mark.anyio
async def test_soft_delete_not_found(
    repository,
    mock_collection
):
    mock_collection.update_one.return_value.modified_count = 0

    result = await repository.soft_delete(
        ObjectId(),
        ObjectId()
    )

    assert result is False