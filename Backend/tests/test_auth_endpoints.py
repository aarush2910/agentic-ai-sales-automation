from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.router import api_router
from app.services.auth_service import (
    InvalidCredentials, LoginResult, RegistrationConflict, RegistrationResult,
)

BASE = "/api/v1/auth"
LOGIN = {"email": "demo@example.com", "password": "demo-only phrase for tests"}
BODY = {"user": {"full_name": "Demo", **LOGIN},
        "organization": {"name": "Demo Team", "slug": "demo-team"}}


@pytest.fixture
def client():
    app = FastAPI()
    app.state.database = MagicMock()
    app.include_router(api_router)
    with TestClient(app, base_url="https://testserver") as http:
        yield http


@pytest.fixture(autouse=True)
def service():
    with patch("app.api.v1.endpoints.auth.AuthService") as factory:
        mock = AsyncMock()
        factory.with_smtp.return_value = factory.return_value = mock
        yield mock


def test_router(client):
    paths = client.get("/openapi.json").json()["paths"]
    for suffix in ("/register", "/login", "/verify-email"):
        assert "post" in paths[BASE + suffix]
    assert "/api/v1/health" in paths
    assert any(p.startswith("/api/v1/leads") for p in paths)


@pytest.mark.parametrize("status", ["accepted", "unconfirmed"])
def test_register(client, service, status):
    now = datetime.now(UTC)
    service.register.return_value = RegistrationResult(
        user=dict(id="a"*24, full_name="Demo", email=LOGIN["email"], is_active=True,
                  is_verified=False, created_at=now),
        organization=dict(id="b"*24, created_at=now, **BODY["organization"]),
        verification_email=status,
    )
    response = client.post(BASE + "/register", json=BODY)
    assert response.status_code == 201
    assert response.json()["verification_email"] == status
    assert "password" not in response.text
    service.register.assert_awaited_once()


def test_conflict(client, service):
    service.register.side_effect = RegistrationConflict("private")
    response = client.post(BASE + "/register", json=BODY)
    assert response.status_code == 409 and "private" not in response.text


def test_config_missing(client, monkeypatch):
    from app.services.auth_service import AuthService
    monkeypatch.delenv("SALES_SMTP_PASSWORD", raising=False)
    with patch("app.api.v1.endpoints.auth.AuthService", AuthService):
        assert client.post(BASE + "/register", json=BODY).status_code == 503


def test_login_cookie(client, service):
    service.login.return_value = LoginResult(
        tokens=dict(access_token="access-only", expires_in=900), refresh_token="cookie-only")
    response = client.post(BASE + "/login", json=LOGIN)
    assert response.status_code == 200
    assert response.json()["access_token"] == "access-only"
    assert "cookie-only" not in response.text
    assert response.headers["cache-control"] == "no-store"
    for value in ("sales_refresh=cookie-only", "HttpOnly", "Secure", "SameSite=strict",
                  "Path=/api/v1/auth", "Max-Age=604800"):
        assert value in response.headers["set-cookie"]


def test_login_denied(client, service):
    service.login.side_effect = InvalidCredentials()
    response = client.post(BASE + "/login", json=LOGIN)
    assert response.status_code == 401
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("ok,status", [(True, 200), (False, 400)])
def test_verify(client, ok, status):
    with patch("app.api.v1.endpoints.auth.EmailVerificationService") as factory:
        factory.return_value.confirm = AsyncMock(return_value=ok)
        response = client.post(BASE + "/verify-email", json={"token": "private-value"})
        assert response.status_code == status
        assert "private-value" not in response.text
        if ok:
            assert response.json() == {"verified": True}


@pytest.mark.parametrize("route,body", [
    ("login", dict(LOGIN, email="bad")),
    ("register", dict(BODY, user=dict(BODY["user"], role="owner"))),
    ("verify-email", {"token": "private-value"*30}),
])
def test_redaction(client, route, body):
    response = client.post(BASE + "/" + route, json=body)
    assert response.status_code == 422
    assert LOGIN["password"] not in response.text and "private-value" not in response.text


def test_signup_verify_login(client, monkeypatch):
    import secrets
    from urllib.parse import parse_qs, urlsplit
    import mongomock
    from app.services.auth_service import AuthService

    for name, value in {
        "HOST": "smtp.example.com", "PORT": "587", "MODE": "starttls",
        "USERNAME": "demo", "PASSWORD": "demo", "SENDER": "team@example.com",
        "FRONTEND_ORIGIN": "http://localhost:5173",
    }.items():
        monkeypatch.setenv("SALES_SMTP_" + name, value)
    monkeypatch.setenv("SALES_JWT_KEY", secrets.token_hex(32))
    db = client.app.state.database
    memory = mongomock.MongoClient().db
    tables = {}
    for name in ("users", "organizations", "memberships", "sessions"):
        table = memory[name]
        adapter = AsyncMock()
        adapter.insert_one.side_effect = lambda doc, session=None, t=table: t.insert_one(doc)
        adapter.find_one.side_effect = table.find_one
        adapter.update_one.side_effect = table.update_one
        tables[name] = adapter
    db.__getitem__.side_effect = tables.__getitem__
    session = db.client.start_session.return_value
    session.__aenter__.return_value = session

    async def run(callback, **kwargs):
        await callback(session)

    session.with_transaction = AsyncMock(side_effect=run)
    with patch("app.api.v1.endpoints.auth.AuthService", AuthService), patch("smtplib.SMTP") as smtp:
        send = smtp.return_value.__enter__.return_value.send_message
        send.return_value = {}
        assert client.post(BASE + "/register", json=BODY).status_code == 201
        assert client.post(BASE + "/login", json=LOGIN).status_code == 401
        link = send.call_args.args[0].get_content().splitlines()[2]
        token = parse_qs(urlsplit(link).fragment)["token"][0]
        assert client.post(BASE + "/verify-email", json={"token": token}).status_code == 200
        assert client.post(BASE + "/verify-email", json={"token": token}).status_code == 400
        assert client.post(BASE + "/login", json=LOGIN).status_code == 200
