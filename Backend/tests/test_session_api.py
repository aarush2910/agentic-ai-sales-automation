import secrets
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock

import mongomock
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.router import api_router
from app.core.access_tokens import create_access_token, verify_access_token
from app.core.refresh_tokens import create_refresh_session
from app.models.auth_base import utc_now
from app.models.user import UserModel

BASE = "/api/v1/auth"
ORIGIN = "https://testserver"
COOKIE = "sales_refresh"


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setenv("SALES_AUTH_ORIGIN", ORIGIN)
    monkeypatch.setenv("SALES_JWT_KEY", secrets.token_hex(32))
    app = FastAPI()
    app.include_router(api_router)
    data = mongomock.MongoClient().db
    user = UserModel(full_name="Demo", email="test@example.com",
                     password_hash="fake", is_verified=True)
    session, token = create_refresh_session(user.id)
    data.users.insert_one(user.to_document())
    data.sessions.insert_one(session.to_document())
    app.state.database = {}
    for table in ("users", "sessions", "leads"):
        app.state.database[table] = MagicMock(**{
            method: AsyncMock(side_effect=getattr(data[table], method))
            for method in ("find_one", "find_one_and_update", "update_one")
        })
    app.state.database["leads"].find = MagicMock()
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        client.cookies.set(COOKIE, token.get_secret_value(), domain="testserver.local", path=BASE)
        yield client, data, session, token.get_secret_value()


def test_rotation_and_replay(setup):
    client, data, session, old = setup
    result = client.post(BASE + "/refresh")
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    identity = verify_access_token(result.json()["access_token"])
    assert identity.session_id == session.id
    assert identity.user_id == session.user_id
    new = client.cookies.get(COOKIE)
    assert new and old != new and new not in result.text
    for flag in ("HttpOnly", "Secure", "SameSite=strict", "Path=/api/v1/auth"):
        assert flag in result.headers["set-cookie"]
    assert data.sessions.count_documents({}) == 1
    replay = client.post(BASE + "/refresh", headers={"Cookie": f"{COOKIE}={old}"})
    assert replay.status_code == 401 and "set-cookie" not in replay.headers
    assert client.post(BASE + "/refresh").status_code == 200


def test_logout_blocks_access_and_refresh(setup):
    client, data, session, old = setup
    bearer = {"Authorization": "Bearer " + create_access_token(session).access_token}
    # Missing organization_id reaches validation only while authenticated.
    assert client.get("/api/v1/leads", headers=bearer).status_code == 422
    result = client.post(BASE + "/logout")
    assert result.status_code == 204 and not result.content
    assert "Max-Age=0" in result.headers["set-cookie"]
    assert not client.cookies.get(COOKIE)
    assert data.sessions.find_one()["is_revoked"]
    assert client.get("/api/v1/leads", headers=bearer).status_code == 401
    assert client.post(BASE + "/refresh", headers={"Cookie": f"{COOKIE}={old}"}).status_code == 401


@pytest.mark.parametrize("route", ["/refresh", "/logout"])
@pytest.mark.parametrize("case", ["missing", "invalid", "revoked", "expired", "foreign", "no_origin"])
def test_rejection(setup, route, case):
    client, db, session, old = setup
    if case == "missing":
        client.cookies.clear()
    elif case == "invalid":
        client.cookies.clear()
        client.cookies.set(COOKIE, old[:-1] + ("0" if old[-1] != "0" else "1"))
    elif case == "revoked":
        db.sessions.update_one({}, {"$set": {"is_revoked": True}})
    elif case == "expired":
        db.sessions.update_one({}, {"$set": {"expires_at": utc_now() - timedelta(seconds=1)}})
    elif case == "foreign":
        client.headers["origin"] = "https://other.example"
    else:
        del client.headers["origin"]
    before = db.sessions.find_one()
    response = client.post(BASE + route)
    assert response.status_code == (403 if case in ("foreign", "no_origin") else 401)
    assert db.sessions.find_one() == before


@pytest.mark.parametrize("field", ["is_active", "is_verified"])
def test_account_no_longer_eligible(setup, field):
    client, db, *_ = setup
    db.users.update_one({}, {"$set": {field: False}})
    assert client.post(BASE + "/refresh").status_code == 401
    assert db.sessions.find_one()["is_revoked"]


def test_stale_logout_cannot_revoke_rotated_session(setup):
    client, db, _, old = setup
    assert client.post(BASE + "/refresh").status_code == 200
    assert client.post(BASE + "/logout", headers={"Cookie": f"{COOKIE}={old}"}).status_code == 401
    assert not db.sessions.find_one()["is_revoked"]
    assert client.post(BASE + "/logout").status_code == 204
