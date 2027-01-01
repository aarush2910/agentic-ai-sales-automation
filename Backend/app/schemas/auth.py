"""Public authentication contracts. Database models stay internal."""
from datetime import datetime
from typing import Annotated, Literal

from bson import ObjectId
from pydantic import (
    BaseModel, BeforeValidator, ConfigDict, EmailStr, Field, SecretStr,
    StringConstraints, field_validator,
)

from app.utils.email import normalize_email


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


def _as_string(value: object) -> object:
    return str(value) if isinstance(value, ObjectId) else value


ResponseId = Annotated[str, BeforeValidator(_as_string), Field(pattern=r"^[a-fA-F0-9]{24}$")]


class _Request(BaseModel):
    # Do not apply global whitespace stripping to passwords.
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class _Credentials(_Request):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_address(cls, value: str) -> str:
        return normalize_email(value)


class RegisterRequest(_Credentials):
    full_name: Name
    password: SecretStr = Field(min_length=15, max_length=128, exclude=True, repr=False)

    @field_validator("password")
    @classmethod
    def reject_blank(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("Password cannot be blank")
        return value


class LoginRequest(_Credentials):
    # Existing accounts can have passwords from an older registration policy.
    password: SecretStr = Field(min_length=1, max_length=128, exclude=True, repr=False)


class OrganizationCreate(_Request):
    name: Name
    slug: str = Field(max_length=63, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: ResponseId
    full_name: str
    email: EmailStr
    is_verified: bool
    is_active: bool
    created_at: datetime


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: ResponseId
    name: str
    slug: str
    created_at: datetime


class TokenResponse(BaseModel):
    """Access token goes to the client. Set refresh tokens separately via HttpOnly cookies."""
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    access_token: str = Field(min_length=1, repr=False)
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(gt=0, strict=True, description="Lifetime in seconds")
