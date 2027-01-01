from enum import StrEnum

from pydantic import Field

from app.models.auth_base import AuthDocument, MongoDate, MongoId, utc_now


class MembershipRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"


class MembershipModel(AuthDocument):
    user_id: MongoId
    organization_id: MongoId
    role: MembershipRole = MembershipRole.MEMBER
    is_active: bool = True
    joined_at: MongoDate = Field(default_factory=utc_now)

    def to_document(self) -> dict:
        document = super().to_document()
        document["role"] = self.role.value
        return document
