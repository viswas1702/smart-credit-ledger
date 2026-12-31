from datetime import datetime, timezone
import re
from unittest.mock import Mock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert
from sqlalchemy.pool import StaticPool

from backend import customers as customer_api
from backend.auth import signed_in_phone
from backend.main import app
from database.auth_tables import users
from database.book_tables import books
from database.customer_tables import customers
from database.transaction_tables import transactions


def test_customers_are_scoped_to_an_owned_book(monkeypatch):
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    customers.metadata.create_all(engine)
    monkeypatch.setattr(customer_api, "engine", engine)
    owner = "+919876543210"
    other_owner = "+919876543211"
    monkeypatch.setitem(app.dependency_overrides, signed_in_phone, lambda: owner)

    with engine.begin() as connection:
        connection.execute(insert(users), [{"phone": owner}, {"phone": other_owner}])
        connection.execute(insert(books), [
            {"id": 1, "owner_phone": owner, "business_name": "First shop"},
            {"id": 2, "owner_phone": owner, "business_name": "Second shop"},
            {"id": 3, "owner_phone": other_owner, "business_name": "Other owner's shop"},
        ])

    details = {"name": "Ravi", "phone": "+91 98765 43212"}
    with TestClient(app) as client:
        created = client.post("/api/books/1/customers", json=details)
        assert created.status_code == 201
        customer = created.json()
        assert customer["phone"] == "+919876543212"
        assert client.get("/api/books/1/customers").json() == [
            {**customer, "balance_paise": 0, "last_transaction_at": None}
        ]
        assert client.get("/api/books/2/customers").json() == []
        assert client.get("/api/books/3/customers").status_code == 404
        assert client.post("/api/books/3/customers", json=details).status_code == 404

        customer_id = customer["id"]
        latest_entry = datetime(2026, 1, 10, 11, tzinfo=timezone.utc)
        earlier_entry = datetime(2026, 1, 10, 10, tzinfo=timezone.utc)
        with engine.begin() as connection:
            connection.execute(insert(transactions), [
                {"customer_id": customer_id, "type": "credit", "amount": 50_000, "created_at": latest_entry},
                {"customer_id": customer_id, "type": "payment", "amount": 20_000, "created_at": earlier_entry},
            ])
        listed = client.get("/api/books/1/customers").json()
        assert len(listed) == 1
        entry_time = datetime.fromisoformat(listed[0].pop("last_transaction_at"))
        assert entry_time.replace(tzinfo=timezone.utc) == latest_entry
        assert listed[0] == {**customer, "balance_paise": 30_000}
        builder = Mock(wraps=customer_api.build_customers_pdf)
        monkeypatch.setattr(customer_api, "build_customers_pdf", builder)
        report = client.get("/api/books/1/customers/report.pdf")
        assert report.status_code == 200
        assert report.headers["content-type"] == "application/pdf"
        assert report.headers["cache-control"] == "no-store"
        assert "book-1-customers.pdf" in report.headers["content-disposition"]
        assert report.content.startswith(b"%PDF-")
        report_book, report_customers = builder.call_args.args
        assert report_book["business_name"] == "First shop"
        assert [row["id"] for row in report_customers] == [customer_id]
        assert sum(row["balance_paise"] for row in report_customers) == 30_000
        assert client.get("/api/books/2/customers/report.pdf").status_code == 200
        assert builder.call_args.args[1] == []
        assert client.get("/api/books/3/customers/report.pdf").status_code == 404

    engine.dispose()


def test_customers_report_handles_multiple_pages_and_escaped_names():
    rows = [{"name": "Customer <A & B> " * 5, "phone": "9876543210", "balance_paise": 12345}
            for _ in range(100)]
    pdf = customer_api.build_customers_pdf({"business_name": "Shop <A & B>", "location": None}, rows)
    assert pdf.startswith(b"%PDF-")
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) > 1
