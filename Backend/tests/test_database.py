from unittest.mock import AsyncMock
from types import SimpleNamespace
from fastapi.testclient import TestClient

from app.main import app
from app.api.dependencies import get_database


def test_database_health(monkeypatch):

    mock_db = SimpleNamespace(
        name="sales_automation",
        command=AsyncMock(return_value={"ok": 1})
    )

    async def override_database():
        return mock_db

    monkeypatch.setitem(
        app.dependency_overrides,
        get_database,
        override_database
    )

    client = TestClient(app)

    try:
        response = client.get("/api/v1/health/db")

        assert response.status_code == 200
        assert response.json() == {
            "status": "connected",
            "database": "sales_automation"
        }

        mock_db.command.assert_awaited_once_with("ping")

    finally:
        client.close()