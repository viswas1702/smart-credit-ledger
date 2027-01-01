from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import Connection, case, func, select, update
from sqlalchemy.orm import Session

from database.customer_tables import customers
from database.transaction_tables import Transaction, transaction_delta, transactions

from .auth import signed_in_phone
from .services.book_access import require_book_access
from .services.connection import engine
RequestKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=64,
                                  pattern=r"^[A-Za-z0-9_-]+$")]
from .services.ledger_report import build_ledger_pdf

router = APIRouter(prefix="/api/books/{book_id}/customers/{customer_id}/ledger", tags=["ledger"])


class NewTransaction(BaseModel):
    type: Literal["credit", "payment"]
    amount: int = Field(strict=True, gt=0, le=9_999_999_999, description="Amount in whole paise")


def require_customer(connection: Connection, book_id: int, customer_id: int, *, lock: bool = False):
    query = select(customers.c.name, customers.c.phone, customers.c.balance_paise, customers.c.last_transaction_at).where(
        customers.c.id == customer_id, customers.c.book_id == book_id
    )
    if lock:
        query = query.with_for_update()
    customer = connection.execute(query).mappings().one_or_none()
    if customer is None:
        raise HTTPException(404, "Customer not found.")
    return customer


def read_ledger(connection: Connection, customer_id: int):
    query = select(
        transactions.c.id, transactions.c.type, transactions.c.amount, transactions.c.created_at,
    ).where(transactions.c.customer_id == customer_id).order_by(transactions.c.id)
    balance = 0
    entries = []
    for row in connection.execute(query).mappings():
        balance += row["amount"] if row["type"] == "credit" else -row["amount"]
        entries.append(dict(row, balance_paise=balance))
    return {"balance_paise": balance, "transactions": entries[::-1]}


@router.get("")
def get_ledger(book_id: int, customer_id: int, response: Response, phone: str = Depends(signed_in_phone)):
    with engine.connect() as connection:
        require_book_access(connection, book_id, phone)
        require_customer(connection, book_id, customer_id)
        ledger = read_ledger(connection, customer_id)
    response.headers["Cache-Control"] = "no-store"
    return ledger


def ledger_balance(connection: Connection, customer_id: int) -> int:
    return int(connection.scalar(select(func.coalesce(func.sum(transaction_delta), 0)).where(
        transactions.c.customer_id == customer_id
    )))


def balance_after(balance: int, entry: NewTransaction) -> int:
    if entry.type == "credit":
        return balance + entry.amount
    if entry.amount > balance:
        raise HTTPException(409, "The payment exceeds the amount owed.")
    return balance - entry.amount


def insert_transaction(connection: Connection, customer_id: int, entry: NewTransaction, *, idempotency_key=None):
    # Manual and confirmed AI entries share the caller's transaction and customer lock.
    with Session(bind=connection) as session:
        record = Transaction(customer_id=customer_id, type=entry.type, amount=entry.amount,
                             idempotency_key=idempotency_key)
        session.add(record)
        session.flush()
        delta = entry.amount if entry.type == "credit" else -entry.amount
        last = customers.c.last_transaction_at
        return session.execute(update(customers).where(customers.c.id == customer_id).values(
            balance_paise=customers.c.balance_paise + delta,
            last_transaction_at=case((last > record.created_at, last), else_=record.created_at),
        ).returning(customers.c.balance_paise, customers.c.last_transaction_at)).mappings().one()


@router.post("", status_code=201)
def record_transaction(
    book_id: int, customer_id: int, data: NewTransaction, response: Response, idempotency_key: RequestKey,
    phone: str = Depends(signed_in_phone), summary: bool = False,
):
    with engine.begin() as connection:
        require_book_access(connection, book_id, phone, permission=data.type)
        # Serialize writes to this customer so concurrent repayments see the latest balance.
        customer = require_customer(connection, book_id, customer_id, lock=True)
        previous = connection.execute(select(Transaction.type, Transaction.amount).where(
            Transaction.customer_id == customer_id,
            Transaction.idempotency_key == idempotency_key,
        )).one_or_none()
        expected_balance = None
        if previous:
            if previous.type != data.type or previous.amount != data.amount:
                raise HTTPException(409, "This submission key was already used for different changes.")
        else:
            if data.type == "payment":
                expected_balance = balance_after(customer["balance_paise"], data)
            customer = insert_transaction(connection, customer_id, data, idempotency_key=idempotency_key)
        if summary:
            ledger = {"balance_paise": customer["balance_paise"], "last_transaction_at": customer["last_transaction_at"]}
        else:
            ledger = read_ledger(connection, customer_id)
        if expected_balance is not None:
            # Preserve the mismatch guard even when the caller doesn't need the history.
            actual = ledger_balance(connection, customer_id) if summary else ledger["balance_paise"]
            if actual != expected_balance:
                raise HTTPException(409, "Customer balance is out of sync. Payment was not saved.")
    response.headers["Cache-Control"] = "no-store"
    return ledger


@router.get("/report.pdf", response_class=Response, responses={
    200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}
})
def download_ledger_report(book_id: int, customer_id: int, phone: str = Depends(signed_in_phone)):
    with engine.connect() as connection:
        book = require_book_access(connection, book_id, phone, permission="download_report")
        customer = require_customer(connection, book_id, customer_id)
        ledger = read_ledger(connection, customer_id)

    return Response(
        build_ledger_pdf(book, customer, ledger),
        media_type="application/pdf",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="customer-{customer_id}-statement.pdf"',
        },
    )
