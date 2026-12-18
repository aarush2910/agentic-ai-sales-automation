import pytest
from pydantic import ValidationError

from app.schemas.lead import LeadUpdate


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