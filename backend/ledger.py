from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import Connection, insert, select

from database.customer_tables import customers
from database.transaction_tables import transactions

from .auth import signed_in_phone
from .customers import require_owned_book
from .services.connection import engine

router = APIRouter(prefix="/api/books/{book_id}/customers/{customer_id}/ledger", tags=["ledger"])


class NewTransaction(BaseModel):
    type: Literal["credit", "payment"]
    amount: int = Field(strict=True, gt=0, le=9_999_999_999, description="Amount in whole paise")


def require_customer(connection: Connection, book_id: int, customer_id: int, *, lock: bool = False):
    query = select(customers.c.id).where(customers.c.id == customer_id, customers.c.book_id == book_id)
    if lock:
        query = query.with_for_update()
    if connection.scalar(query) is None:
        raise HTTPException(404, "Customer not found.")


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
        require_owned_book(connection, book_id, phone)
        require_customer(connection, book_id, customer_id)
        ledger = read_ledger(connection, customer_id)
    response.headers["Cache-Control"] = "no-store"
    return ledger


@router.post("", status_code=201)
def record_transaction(
    book_id: int, customer_id: int, data: NewTransaction, response: Response,
    phone: str = Depends(signed_in_phone),
):
    with engine.begin() as connection:
        require_owned_book(connection, book_id, phone)
        # Serialize writes to this customer so concurrent repayments see the latest balance.
        require_customer(connection, book_id, customer_id, lock=True)
        ledger = read_ledger(connection, customer_id)
        if data.type == "payment" and data.amount > ledger["balance_paise"]:
            raise HTTPException(409, "The payment exceeds the amount owed.")
        connection.execute(insert(transactions).values(customer_id=customer_id, **data.model_dump()))
        ledger = read_ledger(connection, customer_id)
    response.headers["Cache-Control"] = "no-store"
    return ledger
