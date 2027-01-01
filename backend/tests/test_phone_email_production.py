from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select

from backend import auth
from backend.main import app
from backend.services import phone_email
from database.auth_tables import metadata, sessions

origin = "https://ledger.example"
client = TestClient(app, base_url="https://api.example")
endpoint = "/api/auth/phone-email/token"


@pytest.fixture
def provider(monkeypatch, tmp_path):
    monkeypatch.setenv("PHONE_EMAIL_CLIENT_ID", "123")
    monkeypatch.setenv("FRONTEND_URL", origin + "/")
    engine = create_engine("sqlite:///" + str(tmp_path / "sessions.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(auth, "engine", engine)
    response = Mock(status_code=200)
    response.json.return_value = {"country_code": "+91", "phone_no": "9876543210"}
    post = Mock(return_value=response)
    monkeypatch.setattr(phone_email.httpx2, "post", post)
    yield post
    engine.dispose()


def login(source=origin, **fields):
    return client.post(endpoint, headers={"Origin": source},
                       json={"access_token": "test-token", **fields})


def test_exchange_creates_session_and_logout_revokes_it(provider):
    result = login()
    assert result.status_code == 200
    assert result.json()["phone"] == "+919876543210"
    assert result.headers["cache-control"] == "no-store"
    provider.assert_called_once_with(
        "https://eapi.phone.email/getuser",
        files={"access_token": (None, "test-token"), "client_id": (None, "123")},
        timeout=8, follow_redirects=False,
    )
    headers = {"Authorization": "Bearer " + result.json()["token"]}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    with auth.engine.connect() as connection:
        assert not connection.scalar(select(sessions.c.token_hash))


def test_configuration_and_untrusted_input(provider, monkeypatch):
    assert login(origin + ".example").status_code == 403
    assert login(phone="123").status_code == 422
    assert login(access_token=" ").status_code == 400
    monkeypatch.delenv("PHONE_EMAIL_CLIENT_ID")
    assert login().status_code == 503
    provider.assert_not_called()


@pytest.mark.parametrize("status,body,expected", [
    (302, {}, 400), (503, {}, 503), (200, {}, 400),
    (200, {"country_code": "91", "phone_no": "9876543210", "client_id": "999"}, 400),
    (200, {"country_code": "91", "phone_no": "9876543210", "success": False}, 400),
])
def test_failed_exchange_creates_no_session(provider, status, body, expected):
    provider.return_value.status_code = status
    provider.return_value.json.return_value = body
    assert login().status_code == expected
    with auth.engine.connect() as connection:
        assert not connection.scalar(select(sessions.c.token_hash))
