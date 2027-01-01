from unittest.mock import Mock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, select, update
from sqlalchemy.pool import StaticPool

from backend import ledger
from backend.auth import signed_in_phone
from backend.main import app
from database.auth_tables import users
from database.book_tables import books
from database.customer_tables import customers
from database.transaction_tables import transactions


def test_ledger_scopes_entries_and_tracks_the_balance(monkeypatch):
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    transactions.metadata.create_all(engine)
    monkeypatch.setattr(ledger, "engine", engine)
    balance_lookup = Mock(wraps=ledger.ledger_balance)
    monkeypatch.setattr(ledger, "ledger_balance", balance_lookup)
    owner = "+919876543210"
    monkeypatch.setitem(app.dependency_overrides, signed_in_phone, lambda: owner)
    with engine.begin() as connection:
        connection.execute(insert(users).values(phone=owner))
        connection.execute(insert(books), [
            {"id": 1, "owner_phone": owner, "business_name": "First shop"},
            {"id": 2, "owner_phone": owner, "business_name": "Second shop"},
        ])
        connection.execute(insert(customers).values(id=1, book_id=1, name="Ravi", phone="9876543211"))

    path = "/api/books/1/customers/1/ledger"
    with TestClient(app) as client:
        assert client.get(path).json() == {"balance_paise": 0, "transactions": []}
        credit = client.post(path, headers={"Idempotency-Key": "credit-1"}, json={"type": "credit", "amount": 50_000})
        assert credit.status_code == 201
        assert credit.json()["balance_paise"] == 50_000
        balance_lookup.assert_not_called()
        with engine.connect() as connection:
            summary = connection.execute(select(customers.c.balance_paise, customers.c.last_transaction_at)).one()
            assert summary.balance_paise == 50_000
            assert summary.last_transaction_at == connection.scalar(select(transactions.c.created_at))

        payment = client.post(path, headers={"Idempotency-Key": "payment-1"}, json={"type": "payment", "amount": 20_000})
        assert payment.status_code == 201
        balance_lookup.assert_not_called()
        history = client.get(path).json()
        assert history["balance_paise"] == 30_000
        assert [entry["balance_paise"] for entry in history["transactions"]] == [30_000, 50_000]

        assert client.post(path, headers={"Idempotency-Key": "overpay"}, json={"type": "payment", "amount": 30_001}).status_code == 409
        assert client.post(path, headers={"Idempotency-Key": "credit-1"}, json={"type": "credit", "amount": 50_000}).json() == history
        assert client.post(path, headers={"Idempotency-Key": "payment-1"}, json={"type": "payment", "amount": 20_000}).json() == payment.json()
        assert client.post(path, headers={"Idempotency-Key": "credit-1"}, json={"type": "credit", "amount": 100}).status_code == 409
        assert client.post(path, json={"type": "credit", "amount": 100}).status_code == 422
        assert client.post(path, json={"type": "credit", "amount": 0}).status_code == 422
        assert client.get("/api/books/2/customers/1/ledger").status_code == 404
        assert client.get(path).json() == history
        # A stale high balance must not allow an overpayment to commit.
        with engine.begin() as connection:
            assert connection.scalar(select(customers.c.balance_paise)) == 30_000
            connection.execute(update(customers).where(customers.c.id == 1).values(balance_paise=40_000))
        stale = client.post(path, headers={"Idempotency-Key": "stale"},
                            json={"type": "payment", "amount": 35_000})
        assert stale.status_code == 409
        assert "out of sync" in stale.json()["detail"]
        assert client.get(path).json() == history
        with engine.begin() as connection:
            assert connection.scalar(select(customers.c.balance_paise)) == 40_000
            connection.execute(update(customers).where(customers.c.id == 1).values(balance_paise=30_000))
        assert client.get("/api/books/2/customers/1/ledger/report.pdf").status_code == 404
        report = client.get(f"{path}/report.pdf")
        assert report.status_code == 200
        assert report.headers["content-type"] == "application/pdf"
        assert report.headers["cache-control"] == "no-store"
        assert report.content.startswith(b"%PDF-")
        # A failed payment does not reserve its key.
        retried = client.post(path, headers={"Idempotency-Key": "overpay"},
                              json={"type": "payment", "amount": 30_000})
        assert retried.status_code == 201
        assert retried.json()["balance_paise"] == 0
        # Replaying a fully paid payment must not run the overpayment check again.
        assert client.post(path, headers={"Idempotency-Key": "overpay"},
                           json={"type": "payment", "amount": 30_000}).json() == retried.json()
        with engine.connect() as connection:
            assert connection.scalar(select(customers.c.balance_paise)) == 0
        # A genuinely new submission of the same amount is allowed.
        assert client.post(path, headers={"Idempotency-Key": "credit-2"},
                           json={"type": "credit", "amount": 50_000}).json()["balance_paise"] == 50_000
        balance_lookup.assert_not_called()

    engine.dispose()
