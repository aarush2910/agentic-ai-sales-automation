from pydantic import Field

from app.models.auth_base import AuthDocument, MongoDate, utc_now


class OrganizationModel(AuthDocument):
    name: str = Field(min_length=1)
    slug: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    is_active: bool = True
    created_at: MongoDate = Field(default_factory=utc_now)
    updated_at: MongoDate = Field(default_factory=utc_now)
