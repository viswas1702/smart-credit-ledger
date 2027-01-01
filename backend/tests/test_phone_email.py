import json
from email.utils import formatdate
from time import time
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend import auth
from backend.main import app
from backend.services import phone_email

real_create_session = auth.create_session
origin = "http://localhost:5173"
client = TestClient(app, base_url=origin, client=("127.0.0.1", 1234))
endpoint = "/api/auth/phone-email"
payload = {"user_json_url": "https://user.phone.email/user_test123.json"}


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv("PHONE_EMAIL_CLIENT_ID", "123")
    monkeypatch.setenv("FRONTEND_URL", origin)
    monkeypatch.setattr(phone_email, "_used", {})
    monkeypatch.setattr(auth, "create_session", Mock(return_value="test-session"))
    connection = Mock()
    monkeypatch.setattr(phone_email, "HTTPSConnection", connection)
    response = connection.return_value.getresponse.return_value
    response.status = 200
    response.getheader.return_value = formatdate(usegmt=True)
    response.read.return_value = b'{"user_country_code":"+91","user_phone_number":"9876543210"}'
    return response


def login():
    return client.post(endpoint, json=payload, headers={"Origin": origin})


def test_sign_in_once(provider):
    result = login()
    assert result.status_code == 200
    assert result.json() == {"phone": "+919876543210", "token": "test-session"}
    assert result.headers["cache-control"] == "no-store"
    assert login().status_code == 409
    auth.create_session.assert_called_once_with("+919876543210")


def test_only_local_when_enabled(provider, monkeypatch):
    assert client.post(endpoint, json=payload).status_code == 403
    assert TestClient(app).post(endpoint, json=payload, headers={"Origin": origin}).status_code == 403
    monkeypatch.delenv("PHONE_EMAIL_CLIENT_ID")
    assert login().status_code == 503
    phone_email.HTTPSConnection.assert_not_called()


def test_reject_untrusted_link_and_phone(provider):
    bad = {"user_json_url": "https://user.phone.email.example.com/user_test.json"}
    assert client.post(endpoint, json=bad, headers={"Origin": origin}).status_code == 400
    forged = dict(payload, phone="+919876543210")
    assert client.post(endpoint, json=forged, headers={"Origin": origin}).status_code == 422
    phone_email.HTTPSConnection.assert_not_called()


def test_reject_expired_or_undated_result(provider):
    provider.getheader.return_value = formatdate(time() - 600, usegmt=True)
    assert login().status_code == 400
    provider.getheader.return_value = None
    assert login().status_code == 400
    auth.create_session.assert_not_called()


def test_reject_wrong_client_and_redirect(provider):
    provider.read.return_value = b'{"client_id":"999","user_country_code":"91","user_phone_number":"9876543210"}'
    assert login().status_code == 400
    provider.status = 302
    assert login().status_code == 400
    auth.create_session.assert_not_called()


@pytest.mark.parametrize("include_client_id", [False, True])
def test_production_widget_creates_and_revokes_session(provider, monkeypatch, tmp_path, include_client_id):
    from sqlalchemy import create_engine
    from database.auth_tables import metadata

    site = "https://ledger.example"
    monkeypatch.setenv("FRONTEND_URL", site + "/")
    engine = create_engine("sqlite:///" + str(tmp_path / "sessions.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(auth, "engine", engine)
    monkeypatch.setattr(auth, "create_session", real_create_session)
    profile = {"user_country_code": "+91", "user_phone_number": "9876543210",
               "user_first_name": "Test", "user_last_name": "User"}
    if include_client_id:
        profile["client_id"] = "123"
    provider.read.return_value = json.dumps(profile).encode()
    remote = TestClient(app, base_url="https://api.example")
    result = remote.post(endpoint, headers={"Origin": site}, json=payload)
    assert result.status_code == 200
    headers = {"Authorization": "Bearer " + result.json()["token"]}
    assert remote.get("/api/auth/me", headers=headers).json() == {"phone": "+919876543210"}
    assert remote.post("/api/auth/logout", headers=headers).status_code == 204
    assert remote.get("/api/auth/me", headers=headers).status_code == 401
    engine.dispose()


def test_production_rejects_wrong_origin_and_mismatched_client(provider, monkeypatch):
    site = "https://ledger.example"
    monkeypatch.setenv("FRONTEND_URL", site)
    assert login().status_code == 403
    phone_email.HTTPSConnection.assert_not_called()
    provider.read.return_value = b'{"client_id":"999","user_country_code":"+91","user_phone_number":"9876543210"}'
    assert client.post(endpoint, headers={"Origin": site}, json=payload).status_code == 400
    auth.create_session.assert_not_called()
