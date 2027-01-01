import secrets
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock

import mongomock
import pytest
from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_lead_service
from app.api.v1.router import api_router
from app.core.access_tokens import create_access_token
from app.core.refresh_tokens import create_refresh_session
from app.models.auth_base import utc_now
from app.models.membership import MembershipModel
from app.models.organization import OrganizationModel
from app.models.user import UserModel

BASE = "/api/v1/leads"


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setenv("SALES_JWT_KEY", secrets.token_hex(32))
    data = mongomock.MongoClient().db
    user = UserModel(full_name="Demo", email="demo@example.com",
                     password_hash="fake", is_verified=True)
    org = OrganizationModel(name="Demo", slug="demo")
    session, _ = create_refresh_session(user.id)
    member = MembershipModel(user_id=user.id, organization_id=org.id)
    db = {}
    for name, item in [("users", user), ("sessions", session), ("memberships", member),
                       ("organizations", org)]:
        data[name].insert_one(item.to_document())
        db[name] = MagicMock(find_one=AsyncMock(side_effect=data[name].find_one))
    app = FastAPI()
    app.state.database = db
    app.include_router(api_router)
    service = AsyncMock()
    service.get_leads.return_value = dict(items=[], total=0, page=1, limit=20, total_pages=0)
    app.dependency_overrides[get_lead_service] = lambda: service
    headers = {"Authorization": "Bearer " + create_access_token(session).access_token}
    with TestClient(app) as client:
        yield client, data, service, headers, {"organization_id": str(org.id)}


@pytest.mark.parametrize("method,path", [
    ("GET", ""), ("GET", "/"+str(ObjectId())), ("POST", ""),
    ("PATCH", "/"+str(ObjectId())), ("DELETE", "/"+str(ObjectId())),
])
def test_no_token(setup, method, path):
    client, _, service, _, _ = setup
    assert client.request(method, BASE+path).status_code == 401
    assert not service.mock_calls


@pytest.mark.parametrize("case", ["invalid", "revoked", "expired", "wrong_user", "disabled", "unverified"])
def test_unauthorized(setup, case):
    client, data, service, headers, params = setup
    if case == "invalid":
        headers["Authorization"] = "Bearer invalid"
    elif case == "revoked":
        data.sessions.update_one({}, {"$set": {"is_revoked": True}})
    elif case == "expired":
        data.sessions.update_one({}, {"$set": {"expires_at": utc_now() - timedelta(days=1)}})
    elif case == "wrong_user":
        data.sessions.update_one({}, {"$set": {"user_id": ObjectId()}})
    else:
        field = "is_active" if case == "disabled" else "is_verified"
        data.users.update_one({}, {"$set": {field: False}})
    assert client.get(BASE, headers=headers, params=params).status_code == 401
    service.get_leads.assert_not_awaited()


@pytest.mark.parametrize("case", ["another_org", "another_user", "inactive_member", "inactive_org"])
def test_forbidden(setup, case):
    client, data, service, headers, params = setup
    if case == "another_org":
        other = OrganizationModel(name="Other", slug="other")
        data.organizations.insert_one(other.to_document())
        params["organization_id"] = str(other.id)
    elif case == "another_user":
        data.memberships.update_one({}, {"$set": {"user_id": ObjectId()}})
    else:
        table = data.memberships if case == "inactive_member" else data.organizations
        table.update_one({}, {"$set": {"is_active": False}})
    assert client.get(BASE, headers=headers, params=params).status_code == 403
    service.get_leads.assert_not_awaited()


@pytest.mark.parametrize("params", [{}, {"organization_id": "bad"}])
def test_workspace_required(setup, params):
    client, _, _, headers, _ = setup
    assert client.get(BASE, headers=headers, params=params).status_code == 422


def test_valid_member(setup):
    client, _, service, headers, params = setup
    assert client.get(BASE, headers=headers, params=params).status_code == 200
    service.get_leads.assert_awaited_once_with(
        organization_id=ObjectId(params["organization_id"]), page=1, limit=20
    )


def test_openapi(setup):
    client, *_ = setup
    paths = client.get("/openapi.json").json()["paths"]
    assert client.get("/api/v1/health").status_code == 200
    assert not paths["/api/v1/auth/login"]["post"].get("security")
    for path in [BASE, BASE + "/{lead_id}"]:
        for action in paths[path].values():
            assert action["security"] == [{"AccessToken": []}]
