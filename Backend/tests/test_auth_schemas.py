import pytest
from pydantic import ValidationError

from app.models.organization import OrganizationModel
from app.models.user import UserModel
from app.schemas.auth import (
    LoginRequest, OrganizationCreate, OrganizationResponse,
    RegisterRequest, TokenResponse, UserResponse,
)

PASSWORD = "  sample test passphrase  "
ACCOUNT = dict(full_name="  Test User ", email="TEST@example.com", password=PASSWORD)


def test_registration():
    request = RegisterRequest(**ACCOUNT)
    assert request.full_name == "Test User"
    assert request.email == "test@example.com"
    assert request.password.get_secret_value() == PASSWORD
    assert "password" not in request.model_dump()
    assert PASSWORD not in repr(request)


@pytest.mark.parametrize("value", ["short", " " * 15, "x" * 129])
def test_invalid_password(value):
    with pytest.raises(ValidationError):
        RegisterRequest(**{**ACCOUNT, "password": value})


@pytest.mark.parametrize("size", [15, 128])
def test_password_boundaries(size):
    RegisterRequest(**{**ACCOUNT, "password": "x" * size})


@pytest.mark.parametrize("field", ["role", "organization_id", "is_verified", "password_hash"])
def test_reject_server_fields(field):
    with pytest.raises(ValidationError):
        RegisterRequest(**ACCOUNT, **{field: "admin"})


def test_login():
    login = LoginRequest(email=ACCOUNT["email"], password=PASSWORD)
    assert login.email == "test@example.com"
    assert login.password.get_secret_value() == PASSWORD
    assert "password" not in login.model_dump(mode="json")


def test_invalid_login_email():
    with pytest.raises(ValidationError):
        LoginRequest(email="invalid", password=PASSWORD)


def test_user_response():
    user = UserModel(full_name="Test User", email=ACCOUNT["email"], password_hash="demo-hash")
    output = UserResponse.model_validate(user)
    assert output.id == str(user.id)
    assert "password_hash" not in output.model_dump()
    assert "demo-hash" not in output.model_dump_json()


def test_organization():
    data = OrganizationCreate(name="  Alpha Team ", slug="alpha-team")
    org = OrganizationModel(**data.model_dump())
    response = OrganizationResponse.model_validate(org)
    assert response.id == str(org.id)
    assert response.name == "Alpha Team"


@pytest.mark.parametrize("slug", ["has spaces", "bad--slug", "-first"])
def test_invalid_slug(slug):
    with pytest.raises(ValidationError):
        OrganizationCreate(name="Test", slug=slug)


def test_token_response():
    result = TokenResponse(access_token="example-token", expires_in=900)
    assert result.model_dump() == dict(access_token="example-token", token_type="bearer",
                                       expires_in=900)
    assert "example-token" not in repr(result)


@pytest.mark.parametrize("extra", [{"expires_in": 0}, {"refresh_token": "secret"}])
def test_invalid_token_response(extra):
    with pytest.raises(ValidationError):
        TokenResponse(**{"access_token": "example", "expires_in": 900, **extra})
