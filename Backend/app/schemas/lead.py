from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, ConfigDict

from app.models.lead import LeadStatus
from bson import ObjectId
from pydantic import field_validator



class LeadCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    company_name: str = Field(min_length=1)
    email: EmailStr

    contact_name: str | None = None
    phone: str | None = None
    website: str | None = None
    country: str | None = None
    industry: str | None = None
    tags: list[str] = Field(default_factory=list)
    notes: str | None = None


class LeadUpdate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    contact_name: str | None = None
    phone: str | None = None
    website: str | None = None
    country: str | None = None
    industry: str | None = None
    notes: str | None = None


class LeadResponse(LeadCreate):

    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    source: str
    status: LeadStatus
    outreach_allowed: bool

    created_at: datetime
    updated_at: datetime
    last_contacted_at: datetime | None = None

    @field_validator("id", "organization_id", mode="before")
    @classmethod
    def convert_object_id(cls, value):
        if isinstance(value, ObjectId):
            return str(value)

        return value

class LeadListResponse(BaseModel):

    items: list[LeadResponse]
    total: int
    page: int
    limit: int
    total_pages: int
    
    
