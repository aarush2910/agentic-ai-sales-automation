from datetime import datetime
from typing import Self

from pydantic import Field, SecretStr, model_validator

from app.models.auth_base import AuthDocument, MongoDate, MongoId, utc_now


class SessionModel(AuthDocument):
    user_id: MongoId
    refresh_token_hash: SecretStr = Field(exclude=True, repr=False, min_length=1)
    created_at: MongoDate = Field(default_factory=utc_now)
    expires_at: MongoDate
    is_revoked: bool = False

    @model_validator(mode="after")
    def check_expiry(self) -> Self:
        if self.expires_at <= self.created_at:
            raise ValueError("Session expiry must follow creation")
        return self

    def is_valid_at(self, now: datetime) -> bool:
        return not self.is_revoked and self.created_at <= now < self.expires_at

    def to_document(self) -> dict:
        document = super().to_document()
        document["refresh_token_hash"] = self.refresh_token_hash.get_secret_value()
        return document
