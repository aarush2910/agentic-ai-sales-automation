from enum import StrEnum
from datetime import datetime, timezone

from bson import ObjectId
from pydantic import BaseModel, Field, ConfigDict, EmailStr
from pydantic import field_validator
from app.utils.email import normalize_email

class LeadStatus(StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    REPLIED = "replied"
    QUALIFIED = "qualified"
    NEGOTIATION = "negotiation"
    CONVERTED = "converted"
    NOT_INTERESTED = "not_interested"
    UNSUBSCRIBED = "unsubscribed"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class LeadModel(BaseModel):

    @field_validator("email", mode="after")
    @classmethod
    def normalize_email_field(cls, value: str) -> str:
        return normalize_email(value)

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        populate_by_name=True
    )

    id: ObjectId = Field(
        default_factory=ObjectId,
        alias="_id"
    )

    organization_id: ObjectId
    company_name: str
    email: EmailStr

    contact_name: str | None = None
    phone: str | None = None
    website: str | None = None
    country: str | None = None
    industry: str | None = None
    is_deleted: bool = False
    deleted_at: datetime | None = None
    
    source: str = "manual"
    status: LeadStatus = LeadStatus.NEW
    tags: list[str] = Field(default_factory=list)
    notes: str | None = None

    outreach_allowed: bool = False

    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    last_contacted_at: datetime | None = None
    
    def to_document(self) -> dict:
        document = self.model_dump(
            mode="python",
            by_alias=True
        )

        document["status"] = self.status.value

        return document