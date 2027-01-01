from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_session_required():
    assert client.get("/api/auth/me").status_code == 401
