from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert
from sqlalchemy.pool import StaticPool

from backend import auth, books as books_api
from backend.main import app
from database.auth_tables import sessions, users
from database.book_tables import books


def test_books_are_private_to_the_signed_in_owner(monkeypatch):
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    monkeypatch.setattr(auth, "engine", engine)
    monkeypatch.setattr(books_api, "engine", engine)
    books.metadata.create_all(engine)
    owner = "+919876543210"
    other_owner = "+919876543211"
    token = "a" * 43

    with engine.begin() as connection:
        connection.execute(insert(users), [{"phone": owner}, {"phone": other_owner}])
        connection.execute(insert(sessions).values(
            phone=owner,
            token_hash=auth.token_hash(token),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ))
        connection.execute(insert(books).values(owner_phone=other_owner, business_name="Other shop"))

    with TestClient(app) as client:
        assert client.get("/api/books").status_code == 401
        headers = {"Authorization": f"Bearer {token}"}
        assert client.get("/api/books", headers=headers).json() == []
        created = client.post("/api/books", headers=headers, json={"business_name": "My shop"})
        assert created.status_code == 201
        assert created.json()["location"] is None
        assert created.json()["business_type"] is None

        located = client.post("/api/books", headers=headers, json={
            "business_name": "Second shop",
            "location": "Pedapadu Road, Srikakulam",
            "business_type": "Retailer",
        })
        assert located.status_code == 201
        assert located.json()["location"] == "Pedapadu Road, Srikakulam"
        assert located.json()["business_type"] == "Retailer"
        for business_type in books_api.BusinessType:
            assert books_api.NewBook(business_name="Shop", business_type=business_type.value).business_type == business_type
        invalid = client.post("/api/books", headers=headers, json={
            "business_name": "Invalid type", "business_type": "Unknown",
        })
        assert invalid.status_code == 422
        assert client.get("/api/books", headers=headers).json() == [created.json(), located.json()]
