import json
from datetime import datetime, timezone

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, select
from sqlalchemy.pool import StaticPool

from backend import chat, chat_changes, chat_tools, ledger
from backend.auth import signed_in_phone
from backend.main import app
from backend.migrate_customer_balances import migrate
from database.auth_tables import users
from database.book_tables import books
from database.customer_tables import customers
from database.transaction_tables import transactions


@pytest.fixture
def ledger_db(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    transactions.metadata.create_all(engine)
    monkeypatch.setattr(chat_tools, "engine", engine)
    monkeypatch.setattr(chat_changes, "engine", engine)
    monkeypatch.setattr(chat, "engine", engine)
    monkeypatch.setattr(ledger, "engine", engine)
    owner, other = "+12025550100", "+12025550101"
    with engine.begin() as connection:
        connection.execute(insert(users), [{"phone": owner}, {"phone": other}])
        connection.execute(insert(books), [
            {"id": 1, "owner_phone": owner, "business_name": "First shop"},
            {"id": 2, "owner_phone": other, "business_name": "Private shop"},
        ])
        connection.execute(insert(customers), [
            {"id": 1, "book_id": 1, "name": "Sample", "phone": "2025550102"},
            {"id": 2, "book_id": 2, "name": "Sample", "phone": "2025550103"},
        ])
        connection.execute(insert(transactions), [
            {"customer_id": 1, "type": "credit", "amount": 15000,
             "created_at": datetime(2026, 11, 30, 18, 30, tzinfo=timezone.utc)},
            {"customer_id": 1, "type": "payment", "amount": 2345,
             "created_at": datetime(2026, 12, 1, 18, 29, tzinfo=timezone.utc)},
            {"customer_id": 1, "type": "payment", "amount": 310,
             "created_at": datetime(2026, 12, 1, 18, 30, tzinfo=timezone.utc)},
            {"customer_id": 2, "type": "credit", "amount": 90000,
             "created_at": datetime(2026, 12, 1, 11, 0, tzinfo=timezone.utc)},
        ])
        migrate(connection)
    yield engine, owner
    engine.dispose()


def test_tools_scope_reads_to_owner_and_filter_period_in_india_time(ledger_db):
    _, owner = ledger_db
    assert [row["id"] for row in chat_tools.run_tool("list_books", {}, owner)["items"]] == [1]
    matches = chat_tools.run_tool("search_customers", {"query": "Sample"}, owner)["items"]
    assert [row["customer_id"] for row in matches] == [1]
    assert "phone" not in matches[0]
    assert chat_tools.run_tool("get_customer_balance", {"book_id": 2, "customer_id": 2}, owner).get("error")
    assert chat_tools.run_tool("get_book_summary", {"book_id": 1}, owner)["outstanding_paise"] == 12345
    outstanding = chat_tools.run_tool("list_outstanding_customers", {}, owner)
    assert [row["customer_id"] for row in outstanding["items"]] == [1]
    result = chat_tools.run_tool("list_transactions", {"from_date": "2026-12-01", "to_date": "2026-12-01"}, owner)
    assert result["transaction_count"] == 2
    assert result["credits_paise"] == 15000
    assert result["payments_paise"] == 2345
    assert {row["business_name"] for row in result["items"]} == {"First shop"}


def test_gemini_tool_round_trip_and_preview_does_not_write(monkeypatch, ledger_db):
    engine, owner = ledger_db
    monkeypatch.setitem(app.dependency_overrides, signed_in_phone, lambda: owner)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    call = {
        "role": "model",
        "parts": [{
            "functionCall": {"id": "balance-1", "name": "get_customer_balance",
                             "args": {"book_id": 1, "customer_id": 1}},
            "thoughtSignature": "provider-signature",
        }],
    }
    model_calls = []

    def generate(request):
        payload = json.loads(request.content)
        model_calls.append(payload)
        if len(model_calls) == 1:
            content = call
        elif len(model_calls) == 2:
            assert payload["contents"][-2] == call
            result = payload["contents"][-1]["parts"][0]["functionResponse"]
            assert result["id"] == "balance-1" and result["response"]["balance_paise"] == 12345
            content = {"role": "model", "parts": [{
                "text": "**Sample**\n* Balance: 123.45 rupees.\n  \\* Payment: 23.45 rupees."
            }]}
        elif len(model_calls) == 3:
            content = {"role": "model", "parts": [
                {"functionCall": {"id": call_id, "name": "prepare_changes", "args": {"steps": [
                    {"kind": "transaction", "book_id": 1, "customer_id": 1, "type": kind, "amount": amount},
                ]}}}
                for call_id, kind, amount in [("credit", "credit", 100000), ("payment", "payment", 50000)]
            ]}
            content["parts"].append(call["parts"][0])
        else:
            results = [part["functionResponse"] for part in payload["contents"][-1]["parts"]]
            assert [result["id"] for result in results] == ["credit", "payment", "balance-1"]
            assert results[1]["response"]["total_steps"] == 2
            assert results[2]["response"]["balance_paise"] == 12345
            content = {"role": "model", "parts": [{"text": "Review the credit and payment."}]}
        return httpx2.Response(200, json={"candidates": [{"content": content}]})

    async_client = httpx2.AsyncClient
    monkeypatch.setattr(chat.httpx2, "AsyncClient", lambda **kw: async_client(
        transport=httpx2.MockTransport(generate), **kw
    ))
    with TestClient(app) as client:
        lookup = client.post("/api/chat", json={"messages": [{"role": "user", "text": "What is the balance?"}]})
        assert lookup.json() == {"reply": "Sample\nBalance: 123.45 rupees.\n  Payment: 23.45 rupees."}
        response = client.post("/api/chat", json={"messages": [
            {"role": "user", "text": "Check my balance, add 1000 rupees credit, then record a 500 rupee payment."},
        ]})
        assert response.status_code == 200
        proposal = response.json()["action"]
        assert [step["amount"] for step in proposal["plan"]["steps"]] == [100000, 50000]
        assert len(proposal["previews"]) == 2
        with engine.connect() as connection:
            assert connection.scalars(select(transactions.c.id)).all() == [1, 2, 3, 4]

        confirmed = client.post("/api/chat/confirm", json=proposal["plan"])
        assert confirmed.status_code == 201
        assert len(confirmed.json()["receipts"]) == 2
        ledger_response = client.get("/api/books/1/customers/1/ledger")
        assert ledger_response.json()["balance_paise"] == 62345
        with engine.connect() as connection:
            assert connection.scalar(select(customers.c.balance_paise).where(customers.c.id == 1)) == 62345
        assert [entry["type"] for entry in ledger_response.json()["transactions"][:2]] == ["payment", "credit"]


def test_failed_ai_save_restores_existing_customer_summary(monkeypatch, ledger_db):
    engine, owner = ledger_db
    monkeypatch.setitem(app.dependency_overrides, signed_in_phone, lambda: owner)
    summary = select(customers.c.balance_paise, customers.c.last_transaction_at).where(customers.c.id == 1)
    with engine.connect() as connection:
        before = connection.execute(summary).one()
    with TestClient(app) as client:
        response = client.post("/api/chat/confirm", json={"steps": [
            {"kind": "transaction", "book_id": 1, "customer_id": 1, "type": "credit", "amount": 100},
            {"kind": "transaction", "book_id": 1, "customer_id": 1, "type": "payment", "amount": 99999},
        ]})
        assert response.status_code == 409
    with engine.connect() as connection:
        assert connection.execute(summary).one() == before


def test_confirm_dependent_steps_and_roll_back_if_a_later_step_fails(monkeypatch, ledger_db):
    engine, owner = ledger_db
    monkeypatch.setitem(app.dependency_overrides, signed_in_phone, lambda: owner)
    steps = [
        {"kind": "book", "business_name": "New shop"},
        {"kind": "customer", "book_id": "new:1", "name": "New customer", "phone": "2025550104"},
        {"kind": "transaction", "book_id": "new:1", "customer_id": "new:2", "type": "credit", "amount": 600},
        {"kind": "transaction", "book_id": "new:1", "customer_id": "new:2", "type": "payment", "amount": 900},
    ]
    with TestClient(app) as client:
        failed = client.post("/api/chat/confirm", json={"steps": steps})
        assert failed.status_code == 409
        with engine.connect() as connection:
            assert connection.scalars(select(books.c.id)).all() == [1, 2]
            assert connection.scalars(select(customers.c.id)).all() == [1, 2]
            assert connection.scalars(select(transactions.c.id)).all() == [1, 2, 3, 4]

        steps[-1]["amount"] = 100
        preview = chat_changes.preview_changes({"steps": steps}, None, owner)
        assert len(preview.previews) == 4
        assert preview.previews[-1].endswith("5.00.")
        succeed = client.post("/api/chat/confirm", json={"steps": steps})
        assert succeed.status_code == 201
        assert len(succeed.json()["receipts"]) == 4
        assert client.get("/api/books/3/customers/3/ledger").json()["balance_paise"] == 500

        cross_owner = client.post("/api/chat/confirm", json={"steps": [
            {"kind": "transaction", "book_id": 2, "customer_id": 2, "type": "payment", "amount": 100},
        ]})
        assert cross_owner.status_code == 404


def test_name_suggestions_require_confirmation_and_book_listing_includes_all_customers(ledger_db):
    engine, owner = ledger_db
    with engine.begin() as connection:
        connection.execute(insert(books).values(id=3, owner_phone=owner, business_name="nesci hjb"))
        connection.execute(insert(customers).values(id=3, book_id=3, name="Harish", phone="2025550104"))

    nearby = chat_tools.run_tool("list_books", {"query": "Neski Hedje B"}, owner)
    assert nearby["items"] == []
    assert nearby["suggestions"] == [{"name": "nesci hjb"}]
    assert chat_tools.run_tool("list_books", {"query": "Saki Hazari"}, owner)["suggestions"] == []
    for spoken_name in ("nesci hjb", "Nesci H. J. B."):
        exact = chat_tools.run_tool("list_books", {"query": spoken_name}, owner)
        assert [row["id"] for row in exact["items"]] == [3]
    customers_in_book = chat_tools.run_tool("search_customers", {"book_id": 3}, owner)
    assert [row["name"] for row in customers_in_book["items"]] == ["Harish"]
    assert chat_tools.run_tool("search_customers", {"book_id": 2}, owner).get("error")
    customer_hint = chat_tools.run_tool("search_customers", {"query": "Hareesh", "book_id": 3}, owner)
    assert customer_hint["items"] == []
    assert customer_hint["suggestions"] == [{"name": "Harish", "business_name": "nesci hjb", "phone_last_four": "0104"}]
