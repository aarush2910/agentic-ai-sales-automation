from unittest.mock import AsyncMock

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from app.core.exceptions import ConflictException
from app.main import app
from app.models.lead import LeadModel
from app.services.lead_service import LeadService
from app.api.dependencies import (
    get_lead_service,
    get_current_organization_id
)

from app.core.exceptions import (
    ConflictException,
    BadRequestException,
    NotFoundException
)

@pytest.fixture
def organization_id():
    return ObjectId()


@pytest.fixture
def mock_service():
    return AsyncMock(spec=LeadService)


@pytest.fixture
def sample_lead(organization_id):
    return LeadModel(
        organization_id=organization_id,
        company_name="Test Company",
        email="buyer@example.com"
    )


@pytest.fixture
def client(mock_service, organization_id):
    original_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[get_lead_service] = (
        lambda: mock_service
    )

    app.dependency_overrides[get_current_organization_id] = (
        lambda: organization_id
    )

    test_client = TestClient(app)

    try:
        yield test_client

    finally:
        test_client.close()
        app.dependency_overrides = original_overrides

def test_create_lead_success(
    client,
    mock_service,
    sample_lead,
    organization_id
):
    mock_service.create_lead.return_value = sample_lead

    payload = {
        "company_name": "Test Company",
        "email": "buyer@example.com"
    }

    response = client.post(
        "/api/v1/leads",
        json=payload
    )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] == str(sample_lead.id)
    assert data["organization_id"] == str(organization_id)
    assert data["email"] == payload["email"]
    assert "is_deleted" not in data
    assert "deleted_at" not in data

    mock_service.create_lead.assert_awaited_once()

def test_create_duplicate_lead(client, mock_service):
    mock_service.create_lead.side_effect = ConflictException(
        "Lead already exists"
    )

    response = client.post(
        "/api/v1/leads",
        json={
            "company_name": "Test Company",
            "email": "buyer@example.com"
        }
    )

    assert response.status_code == 409

def test_create_lead_invalid_email(client, mock_service):
    response = client.post(
        "/api/v1/leads",
        json={
            "company_name": "Test Company",
            "email": "invalid-email"
        }
    )

    assert response.status_code == 422

    mock_service.create_lead.assert_not_awaited()\

def test_create_lead_restricted_field(client, mock_service):
    response = client.post(
        "/api/v1/leads",
        json={
            "company_name": "Test Company",
            "email": "buyer@example.com",
            "outreach_allowed": True
        }
    )

    assert response.status_code == 422

    mock_service.create_lead.assert_not_awaited()


def test_get_leads_success(
    client,
    mock_service,
    sample_lead,
    organization_id
):
    mock_service.get_leads.return_value = {
        "items": [sample_lead],
        "total": 21,
        "page": 3,
        "limit": 10,
        "total_pages": 3
    }

    response = client.get(
        "/api/v1/leads",
        params={"page": 3, "limit": 10}
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data["items"]) == 1
    assert data["items"][0]["id"] == str(sample_lead.id)
    assert data["total"] == 21
    assert data["page"] == 3
    assert data["limit"] == 10
    assert data["total_pages"] == 3

    mock_service.get_leads.assert_awaited_once_with(
        organization_id=organization_id,
        page=3,
        limit=10
    )

@pytest.mark.parametrize(
    "page, limit",
    [
        (0, 10),
        (-1, 10),
        (1, 0),
        (1, 101),
        ("abc", 10)
    ]
)
def test_get_leads_invalid_pagination(
    client,
    mock_service,
    page,
    limit
):
    response = client.get(
        "/api/v1/leads",
        params={"page": page, "limit": limit}
    )

    assert response.status_code == 422

    mock_service.get_leads.assert_not_awaited()


def test_get_leads_default_pagination(
    client,
    mock_service,
    organization_id
):
    mock_service.get_leads.return_value = {
        "items": [],
        "total": 0,
        "page": 1,
        "limit": 20,
        "total_pages": 0
    }

    response = client.get("/api/v1/leads")

    assert response.status_code == 200
    assert response.json()["items"] == []

    mock_service.get_leads.assert_awaited_once_with(
        organization_id=organization_id,
        page=1,
        limit=20
    )

def test_get_lead_by_id_success(
    client,
    mock_service,
    sample_lead,
    organization_id
):
    mock_service.get_lead_by_id.return_value = sample_lead

    response = client.get(
        f"/api/v1/leads/{sample_lead.id}"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == str(sample_lead.id)
    assert data["email"] == sample_lead.email
    assert data["company_name"] == sample_lead.company_name

    mock_service.get_lead_by_id.assert_awaited_once_with(
        organization_id=organization_id,
        lead_id=str(sample_lead.id)
    )

def test_get_lead_invalid_id(client, mock_service):
    mock_service.get_lead_by_id.side_effect = (
        BadRequestException("Invalid Lead ID")
    )

    response = client.get(
        "/api/v1/leads/invalid-id"
    )

    assert response.status_code == 400
    assert response.json()["success"] is False

def test_get_lead_not_found(client, mock_service):
    mock_service.get_lead_by_id.side_effect = (
        NotFoundException("Lead not found")
    )

    response = client.get(
        f"/api/v1/leads/{ObjectId()}"
    )

    assert response.status_code == 404
    assert response.json()["success"] is False

def test_update_lead_success(
    client,
    mock_service,
    sample_lead,
    organization_id
):
    updated_lead = sample_lead.model_copy(
        update={"country": "Australia"}
    )

    mock_service.update_lead.return_value = updated_lead

    response = client.patch(
        f"/api/v1/leads/{sample_lead.id}",
        json={"country": "Australia"}
    )

    assert response.status_code == 200

    data = response.json()

    assert data["country"] == "Australia"
    assert data["email"] == sample_lead.email

    mock_service.update_lead.assert_awaited_once()

    args = mock_service.update_lead.await_args.kwargs

    assert args["organization_id"] == organization_id
    assert args["lead_id"] == str(sample_lead.id)
    assert args["data"].model_dump(exclude_unset=True) == {
        "country": "Australia"
    }

def test_update_lead_empty_payload(client, mock_service):
    mock_service.update_lead.side_effect = (
        BadRequestException("Empty update")
    )

    response = client.patch(
        f"/api/v1/leads/{ObjectId()}",
        json={}
    )

    assert response.status_code == 400

def test_update_lead_restricted_field(client, mock_service):
    response = client.patch(
        f"/api/v1/leads/{ObjectId()}",
        json={"outreach_allowed": True}
    )

    assert response.status_code == 422

    mock_service.update_lead.assert_not_awaited()

def test_update_lead_not_found(client, mock_service):
    mock_service.update_lead.side_effect = (
        NotFoundException("Lead not found")
    )

    response = client.patch(
        f"/api/v1/leads/{ObjectId()}",
        json={"country": "India"}
    )

    assert response.status_code == 404

def test_delete_lead_success(
    client,
    mock_service,
    organization_id
):
    lead_id = ObjectId()

    mock_service.delete_lead.return_value = None

    response = client.delete(
        f"/api/v1/leads/{lead_id}"
    )

    assert response.status_code == 204
    assert response.content == b""

    mock_service.delete_lead.assert_awaited_once_with(
        organization_id=organization_id,
        lead_id=str(lead_id)
    )

def test_delete_lead_not_found(client, mock_service):
    mock_service.delete_lead.side_effect = (
        NotFoundException("Lead not found")
    )

    response = client.delete(
        f"/api/v1/leads/{ObjectId()}"
    )

    assert response.status_code == 404