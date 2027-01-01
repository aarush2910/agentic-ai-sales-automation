from pydantic import BaseModel, EmailStr, Field, SecretStr, field_validator

from app.models.auth_base import AuthDocument, MongoDate, utc_now
from app.utils.email import normalize_email


class PendingVerification(BaseModel):
    digest: str = Field(pattern=r"^[a-f0-9]{64}$", exclude=True, repr=False)
    email: EmailStr
    expires_at: MongoDate


class UserModel(AuthDocument):
    email_verification: PendingVerification | None = Field(default=None, exclude=True, repr=False)

    full_name: str = Field(min_length=1)
    email: EmailStr
    password_hash: SecretStr = Field(exclude=True, repr=False, min_length=1)
    is_active: bool = True
    is_verified: bool = False
    created_at: MongoDate = Field(default_factory=utc_now)
    updated_at: MongoDate = Field(default_factory=utc_now)

    @field_validator("email")
    @classmethod
    def normalize_address(cls, value: str) -> str:
        return normalize_email(value)

    def to_document(self) -> dict:
        document = super().to_document()
        document["password_hash"] = self.password_hash.get_secret_value()
        if self.email_verification is not None:
            pending = self.email_verification
            document["email_verification"] = {
                "email": pending.email, "digest": pending.digest, "expires_at": pending.expires_at
            }
        return document
