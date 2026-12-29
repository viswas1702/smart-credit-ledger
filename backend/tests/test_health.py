from unittest.mock import Mock

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from backend.main import app, engine

client = TestClient(app)


def test_health_with_database():
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_when_database_is_unavailable(monkeypatch):
    # Only for this test, connecting to the database raises an error.
    monkeypatch.setattr(engine, "connect", Mock(side_effect=SQLAlchemyError("Database is offline")))

    response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
