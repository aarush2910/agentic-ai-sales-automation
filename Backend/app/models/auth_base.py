from datetime import UTC, datetime
from typing import Annotated

from bson import ObjectId
from pydantic import BaseModel, AfterValidator, ConfigDict, Field, PlainSerializer


def utc_now() -> datetime:
    return datetime.now(UTC)


def _mongo_utc(value: datetime) -> datetime:
    # PyMongo's default decoder returns naive UTC. Internal dates use UTC.
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


MongoDate = Annotated[
    datetime, Field(strict=True), AfterValidator(_mongo_utc),
]
MongoId = Annotated[ObjectId, PlainSerializer(str, return_type=str, when_used="json")]


class AuthDocument(BaseModel):
    model_config = ConfigDict(
        arbitrary_types_allowed=True, populate_by_name=True, extra="forbid",
        str_strip_whitespace=True, hide_input_in_errors=True,
    )
    id: MongoId = Field(default_factory=ObjectId, alias="_id")

    def to_document(self) -> dict:
        """For MongoDB writes only. Never return this dictionary from an API."""
        return self.model_dump(mode="python", by_alias=True)
