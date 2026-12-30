import base64
import json

import httpx2
from fastapi.testclient import TestClient

from sqlalchemy import create_engine, insert
from sqlalchemy.pool import StaticPool

from backend import chat, chat_tools
from backend.auth import signed_in_phone
from backend.main import app
from database.auth_tables import users
from database.book_tables import books


def test_transcription_uses_only_the_signed_in_users_book_names(monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, signed_in_phone, lambda: "+12025550100")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    recording = b"Sample audio bytes"
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    books.metadata.create_all(engine)
    monkeypatch.setattr(chat_tools, "engine", engine)
    with engine.begin() as connection:
        connection.execute(insert(users), [{"phone": "+12025550100"}, {"phone": "+12025550101"}])
        connection.execute(insert(books), [
            {"owner_phone": "+12025550100", "business_name": "nesci hjb"},
            {"owner_phone": "+12025550101", "business_name": "Private book"},
        ])

    def generate(request):
        payload = json.loads(request.content)
        assert request.headers["x-goog-api-key"] == "test-key"
        assert "tools" not in payload
        assert payload["model"] == "gemini-transcribe-1"
        assert payload["store"] is False
        assert payload["generation_config"]["transcription_config"] == {
            "mode": {"type": "verbatim"}, "custom_vocabulary": ["nesci hjb"],
        }
        assert payload["input"] == [{
            "type": "audio", "mime_type": "audio/webm",
            "data": base64.b64encode(recording).decode("ascii"),
        }]
        return httpx2.Response(200, json={"status": "completed", "steps": [{
            "type": "model_output", "content": [{
                "type": "text", "text": " Record a 500 rupee payment. ",
                "annotations": [{"language_code": "en-IN"}],
            }],
        }]})

    async_client = httpx2.AsyncClient
    monkeypatch.setattr(chat.httpx2, "AsyncClient", lambda **kwargs: async_client(
        transport=httpx2.MockTransport(generate), **kwargs
    ))
    with TestClient(app) as client:
        result = client.post("/api/chat/transcribe", content=recording,
                             headers={"Content-Type": "audio/webm;codecs=opus"})
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == {"text": "Record a 500 rupee payment.", "language": "en-IN"}
    engine.dispose()


def test_transcription_rejects_unsigned_and_invalid_audio(monkeypatch):
    with TestClient(app) as client:
        url = "/api/chat/transcribe"
        assert client.post(url, content=b"audio", headers={"Content-Type": "audio/wav"}).status_code == 401
        monkeypatch.setitem(app.dependency_overrides, signed_in_phone, lambda: "+12025550100")
        monkeypatch.setattr(chat, "max_audio_bytes", 4)
        assert client.post(url, content=b"not audio", headers={"Content-Type": "text/plain"}).status_code == 415
        assert client.post(url, headers={"Content-Type": "audio/wav"}).status_code == 422
        assert client.post(url, content=b"too large", headers={"Content-Type": "audio/wav"}).status_code == 413
