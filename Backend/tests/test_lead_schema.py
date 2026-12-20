import pytest
from pydantic import ValidationError

from app.schemas.lead import LeadUpdate
from bson import ObjectId
from app.models.lead import LeadModel
from app.schemas.lead import LeadResponse, LeadListResponse

def test_partial_update():
    lead = LeadUpdate(phone="+919876543210")

    assert lead.model_dump(exclude_unset=True) == {
        "phone": "+919876543210"
    }


def test_explicit_null():
    lead = LeadUpdate(notes=None)

    assert lead.model_dump(exclude_unset=True) == {
        "notes": None
    }


def test_unauthorized_field():
    with pytest.raises(ValidationError):
        LeadUpdate.model_validate({"outreach_allowed": True})

def test_lead_response_serialization():
    lead = LeadModel(
        organization_id=ObjectId(),
        company_name="Test Company",
        email="buyer@example.com"
    )

    response = LeadResponse.model_validate(lead)

    result = response.model_dump(mode="json")

    assert result["id"] == str(lead.id)
    assert result["organization_id"] == str(lead.organization_id)
    assert result["email"] == "buyer@example.com"

    assert "is_deleted" not in result
    assert "deleted_at" not in result
    assert "_id" not in result

def test_lead_list_response():
    lead = LeadModel(
        organization_id=ObjectId(),
        company_name="Test Company",
        email="buyer@example.com"
    )

    response = LeadListResponse(
        items=[LeadResponse.model_validate(lead)],
        total=1,
        page=1,
        limit=20,
        total_pages=1
    )

    result = response.model_dump(mode="json")

    assert len(result["items"]) == 1
    assert result["items"][0]["id"] == str(lead.id)
    assert result["total"] == 1
    assert result["total_pages"] == 1