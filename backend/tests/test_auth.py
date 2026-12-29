from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient

from backend import auth
from backend.main import app

client = TestClient(app)
phone = "+919876543210"


def test_send_code(monkeypatch):
    send = Mock()
    service = SimpleNamespace(verifications=SimpleNamespace(create=send))
    monkeypatch.setattr(auth, "verify_service", lambda: service)

    response = client.post("/api/auth/otp", json={"phone": phone})

    assert response.status_code == 202
    assert response.json() == {"resend_after": 60}
    send.assert_called_once_with(to=phone, channel="sms")


def test_approved_code_creates_session(monkeypatch):
    check = Mock(return_value=SimpleNamespace(status="approved"))
    create_session = Mock(return_value="test-session")
    service = SimpleNamespace(verification_checks=SimpleNamespace(create=check))
    monkeypatch.setattr(auth, "verify_service", lambda: service)
    monkeypatch.setattr(auth, "create_session", create_session)

    response = client.post("/api/auth/verify", json={"phone": phone, "code": "123456"})

    assert response.status_code == 200
    assert response.json() == {"token": "test-session", "phone": phone}
    check.assert_called_once_with(to=phone, code="123456")
    create_session.assert_called_once_with(phone)


def test_incorrect_code_does_not_create_session(monkeypatch):
    check = Mock(return_value=SimpleNamespace(status="pending"))
    create_session = Mock()
    service = SimpleNamespace(verification_checks=SimpleNamespace(create=check))
    monkeypatch.setattr(auth, "verify_service", lambda: service)
    monkeypatch.setattr(auth, "create_session", create_session)

    response = client.post("/api/auth/verify", json={"phone": phone, "code": "123456"})

    assert response.status_code == 400
    create_session.assert_not_called()


def test_session_required():
    assert client.get("/api/auth/me").status_code == 401
