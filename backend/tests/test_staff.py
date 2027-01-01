import json

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, insert, select, update
from sqlalchemy.pool import StaticPool

from backend import books as book_api, chat, chat_changes, chat_tools, customers as customer_api, ledger, staff
from backend.auth import signed_in_phone
from backend.main import app
from backend.migrate_customer_balances import migrate
from database.auth_tables import users
from database.book_tables import books
from database.customer_tables import customers
from database.staff_tables import StaffAccess
from database.transaction_tables import transactions

OWNER, WORKER, OTHER = "+12025550100", "+919876543210", "+12025550101"
FLAGS = ("add_customers", "credit", "payment", "download_report")


@pytest.fixture
def workplace(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    transactions.metadata.create_all(engine)
    for module in (book_api, customer_api, ledger, staff, chat, chat_changes, chat_tools):
        monkeypatch.setattr(module, "engine", engine)
    actor = {"phone": OWNER}
    monkeypatch.setitem(app.dependency_overrides, signed_in_phone, lambda: actor["phone"])
    with engine.begin() as connection:
        connection.execute(insert(users), [{"phone": OWNER}, {"phone": OTHER}])
        connection.execute(insert(books), [
            {"id": 1, "owner_phone": OWNER, "business_name": "Shared shop"},
            {"id": 2, "owner_phone": OTHER, "business_name": "Private shop"},
        ])
        connection.execute(insert(customers).values(id=1, book_id=1, name="Ravi", phone="9876543211"))
        connection.execute(insert(transactions).values(customer_id=1, type="credit", amount=10000))
        migrate(connection)
    with TestClient(app) as client:
        yield client, actor, engine
    engine.dispose()


def grant(client, **permissions):
    return client.post("/api/books/1/staff", json={
        "name": "Assistant", "phone": "9876543210", "permissions": permissions,
    })


def test_quick_entry_updates_summary_without_loading_history(workplace, monkeypatch):
    client, actor, engine = workplace
    path = "/api/books/1/customers/1/ledger?summary=true"
    grant(client, payment=True)
    monkeypatch.setattr(ledger, "read_ledger", lambda *_: pytest.fail("Quick entry loaded history"))

    def submit(kind, amount, key):
        return client.post(path, headers={"Idempotency-Key": key}, json={"type": kind, "amount": amount})

    credit = submit("credit", 5050, "sale")
    assert credit.status_code == 201
    assert set(credit.json()) == {"balance_paise", "last_transaction_at"}
    assert credit.json()["balance_paise"] == 15050
    assert credit.json()["last_transaction_at"]
    assert submit("credit", 5050, "sale").json() == credit.json()
    assert submit("credit", 5000, "sale").status_code == 409
    actor["phone"] = WORKER
    assert submit("credit", 100, "forbidden").status_code == 403
    assert submit("payment", 15051, "too-much").status_code == 409
    payment = submit("payment", 15050, "pay")
    assert payment.status_code == 201
    assert payment.json()["balance_paise"] == 0
    assert submit("payment", 15050, "pay").json() == payment.json()
    with engine.begin() as connection:
        connection.execute(update(customers).where(customers.c.id == 1).values(balance_paise=100))
    assert submit("payment", 100, "stale").status_code == 409
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(transactions)) == 3


def test_bulk_customers_are_scoped_and_skip_duplicate_numbers(workplace):
    client, actor, engine = workplace
    path = "/api/books/1/customers/bulk"
    batch = {"customers": [
        {"name": "Existing", "phone": "+91 98765 43211"},
        {"name": "  New customer  ", "phone": "98765-43212"},
        {"name": "Same number", "phone": "+919876543212"},
        {"name": "Another", "phone": "+12025550122"},
    ]}
    assert client.post("/api/books/2/customers/bulk", json=batch).status_code == 404
    grant(client)
    actor["phone"] = WORKER
    assert client.post(path, json=batch).status_code == 403
    actor["phone"] = OWNER
    assert client.put(f"/api/books/1/staff/{WORKER}", json={
        "name": "Assistant", "phone": WORKER, "permissions": {"add_customers": True},
    }).status_code == 200
    actor["phone"] = WORKER
    inserts = []

    @event.listens_for(engine, "before_cursor_execute")
    def count_insert(conn, cursor, statement, params, context, many):
        if context.isinsert:
            inserts.append(statement)

    response = client.post(path, json=batch)
    assert response.status_code == 201
    assert response.json()["skipped"] == [0, 2]
    assert {row["name"] for row in response.json()["created"]} == {"New customer", "Another"}
    assert client.post(path, json=batch).json() == {"created": [], "skipped": [0, 1, 2, 3]}
    assert len(inserts) == 1
    listed = client.get("/api/books/1/customers").json()
    assert len(listed) == 3
    assert all(row["balance_paise"] == 0 and row["last_transaction_at"] is None
               for row in listed if row["name"] != "Ravi")
    actor["phone"] = OTHER
    assert len(client.post("/api/books/2/customers/bulk", json=batch).json()["created"]) == 3


def test_bulk_invalid_payload_does_not_partially_save(workplace):
    client, _, _ = workplace
    valid = {"name": "Test", "phone": "9876543210"}
    for rows in ([], [valid, {"name": "Bad", "phone": "12"}], [valid] * 1001):
        assert client.post("/api/books/1/customers/bulk", json={"customers": rows}).status_code == 422
    assert len(client.get("/api/books/1/customers").json()) == 1


def test_mixed_book_list_uses_one_query_without_auth_lookup(workplace):
    client, actor, engine = workplace
    assert grant(client, credit=True).status_code == 201
    actor["phone"] = OTHER
    assert client.post("/api/books/2/staff", json={
        "name": "Assistant", "phone": OWNER, "permissions": {"payment": True},
    }).status_code == 201
    actor["phone"] = OWNER
    queries = []

    @event.listens_for(engine, "before_cursor_execute")
    def count_query(*args):
        queries.append(1)

    result = client.get("/api/books").json()
    assert len(queries) == 1
    assert [book["id"] for book in result] == [1, 2]
    assert result[0]["is_owner"] and all(result[0]["permissions"].values())
    assert not result[1]["is_owner"]
    assert result[1]["permissions"] == {key: key == "payment" for key in FLAGS}
    assert all("owner_phone" not in book for book in result)

    queries.clear()
    items = chat_tools.run_tool("list_books", {}, OWNER)["items"]
    assert len(queries) == 1
    assert sorted(items, key=lambda book: book["id"]) == result

    queries.clear()
    assert client.get("/api/books/2/customers").status_code == 200
    assert len(queries) == 2  # One staff access check and one customer list query.


def test_owner_manages_access_and_revocation_hides_book(workplace):
    client, actor, _ = workplace
    created = grant(client)
    assert created.status_code == 201
    assert created.json()["phone"] == WORKER
    assert not any(created.json()["permissions"].values())
    assert grant(client).status_code == 409
    assert client.post("/api/books/2/staff", json={"name": "Worker", "phone": WORKER}).status_code == 404
    actor["phone"] = WORKER
    visible = client.get("/api/books").json()
    assert [book["id"] for book in visible] == [1]
    assert visible[0]["is_owner"] is False
    assert client.get("/api/books/1/customers").status_code == 200
    assert client.get("/api/books/1/customers/1/ledger").status_code == 200
    assert client.get("/api/books/1/staff").status_code == 403
    assert grant(client, credit=True).status_code == 403
    assert client.delete(f"/api/books/1/staff/{WORKER}").status_code == 403
    assert client.get("/api/books/2/customers").status_code == 404
    assert [book["id"] for book in chat_tools.run_tool("list_books", {}, WORKER)["items"]] == [1]
    actor["phone"] = OWNER
    assert client.delete(f"/api/books/1/staff/{WORKER}").status_code == 204
    actor["phone"] = WORKER
    assert client.get("/api/books").json() == []
    assert client.get("/api/books/1/customers/1/ledger").status_code == 404
    assert chat_tools.run_tool("list_books", {}, WORKER)["items"] == []


@pytest.mark.parametrize("allowed", FLAGS)
def test_controlled_permissions_enforced_per_operation(workplace, allowed):
    client, actor, _ = workplace
    assert grant(client, **{allowed: True}).status_code == 201
    actor["phone"] = WORKER
    responses = {
        "add_customers": client.post("/api/books/1/customers", json={"name": "New customer", "phone": "9876543212"}),
        "credit": client.post("/api/books/1/customers/1/ledger", headers={"Idempotency-Key": "credit"},
                              json={"type": "credit", "amount": 100}),
        "payment": client.post("/api/books/1/customers/1/ledger", headers={"Idempotency-Key": "payment"},
                               json={"type": "payment", "amount": 100}),
        "download_report": client.get("/api/books/1/customers/1/ledger/report.pdf"),
    }
    for permission, response in responses.items():
        expected = (200 if allowed == "download_report" else 201) if permission == allowed else 403
        assert response.status_code == expected
    report = client.get("/api/books/1/customers/report.pdf")
    assert report.status_code == (200 if allowed == "download_report" else 403)


def test_full_access_and_permission_changes_apply_on_next_request(workplace):
    client, actor, _ = workplace
    grant(client, **dict.fromkeys(FLAGS, True))
    actor["phone"] = WORKER
    assert client.get("/api/books/1/customers/1/ledger/report.pdf").status_code == 200
    actor["phone"] = OWNER
    response = client.put(f"/api/books/1/staff/{WORKER}", json={
        "name": "Assistant", "phone": WORKER, "permissions": {"payment": True},
    })
    assert response.status_code == 200
    actor["phone"] = WORKER
    assert client.get("/api/books/1/customers/1/ledger/report.pdf").status_code == 403
    assert client.post("/api/books/1/customers/1/ledger", headers={"Idempotency-Key": "payment"},
                       json={"type": "payment", "amount": 100}).status_code == 201
    # Staff cannot grant themselves broader access.
    assert client.put(f"/api/books/1/staff/{WORKER}", json={
        "name": "Assistant", "phone": WORKER, "permissions": dict.fromkeys(FLAGS, True),
    }).status_code == 403


def test_ai_cannot_bypass_staff_permissions_and_failed_batch_rolls_back(workplace):
    client, actor, engine = workplace
    grant(client, add_customers=True, payment=True)
    actor["phone"] = WORKER
    plan = {"steps": [
        {"kind": "customer", "book_id": 1, "name": "New customer", "phone": "9876543213"},
        {"kind": "transaction", "book_id": 1, "customer_id": "new:1", "type": "credit", "amount": 100},
    ]}
    assert client.post("/api/chat/confirm", json=plan).status_code == 403
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(customers)) == 1
    assert client.post("/api/chat/confirm", json={"steps": [
        {"kind": "transaction", "book_id": 1, "customer_id": 1, "type": "payment", "amount": 100},
    ]}).status_code == 201
    actor["phone"] = OWNER
    client.delete(f"/api/books/1/staff/{WORKER}")
    actor["phone"] = WORKER
    assert client.post("/api/chat/confirm", json=plan).status_code == 404


def test_permission_input_is_strict_and_owner_cannot_be_added(workplace):
    client, _, _ = workplace
    assert grant(client, credit="false").status_code == 422
    assert client.post("/api/books/1/staff", json={"name": "Owner", "phone": OWNER}).status_code == 422
    assert client.post("/api/books/1/staff", json={"name": "Worker", "phone": "123"}).status_code == 422


@pytest.mark.parametrize("kind,allowed", [("credit", False), ("payment", True)])
def test_chatbot_only_prepares_permitted_actions(workplace, monkeypatch, kind, allowed):
    client, actor, engine = workplace
    grant(client, payment=True)
    actor["phone"] = WORKER
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    requests = []

    def generate(request):
        payload = json.loads(request.content)
        requests.append(payload)
        assert "Reject requests for forbidden actions" in payload["systemInstruction"]["parts"][0]["text"]
        if len(requests) == 1:
            parts = [{"functionCall": {"name": "prepare_changes", "args": {"steps": [
                {"kind": "transaction", "book_id": 1, "customer_id": 1, "type": kind, "amount": 100},
            ]}}}]
        else:
            parts = [{"text": "Review the payment."}]
        return httpx2.Response(200, json={"candidates": [{"content": {"role": "model", "parts": parts}}]})

    original_client = httpx2.AsyncClient
    monkeypatch.setattr(chat.httpx2, "AsyncClient", lambda **options: original_client(
        transport=httpx2.MockTransport(generate), **options))
    reply = client.post("/api/chat", json={"messages": [
        {"role": "user", "text": f"Record this {kind} for Ravi."},
    ]})
    assert reply.status_code == 200
    if allowed:
        assert reply.json()["action"]["plan"]["steps"][0]["type"] == "payment"
        assert len(requests) == 2
    else:
        assert "action" not in reply.json()
        assert "do not have permission to give credit" in reply.json()["reply"]
        assert len(requests) == 1
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(transactions)) == 1
    access = chat_tools.run_tool("list_books", {}, WORKER)["items"][0]
    assert access["permissions"]["payment"] is True
    assert access["permissions"]["credit"] is False


def test_chatbot_discards_allowed_preview_when_another_requested_action_is_forbidden(workplace, monkeypatch):
    client, actor, engine = workplace
    grant(client, payment=True)
    actor["phone"] = WORKER
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    def generate(request):
        parts = [{"functionCall": {"name": "prepare_changes", "args": {"steps": [
            {"kind": "transaction", "book_id": 1, "customer_id": 1, "type": kind, "amount": 100},
        ]}}} for kind in ("payment", "credit")]
        return httpx2.Response(200, json={"candidates": [{"content": {"role": "model", "parts": parts}}]})
    original_client = httpx2.AsyncClient
    monkeypatch.setattr(chat.httpx2, "AsyncClient", lambda **options: original_client(
        transport=httpx2.MockTransport(generate), **options))
    reply = client.post("/api/chat", json={"messages": [
        {"role": "user", "text": "Record a payment and give credit to Ravi."},
    ]})
    assert reply.status_code == 200
    assert "action" not in reply.json()
    assert "No changes have been prepared or saved" in reply.json()["reply"]
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(transactions)) == 1
