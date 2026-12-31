import re
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import Connection, func, insert, select

from database.customer_tables import customers
from database.transaction_tables import transaction_delta, transactions

from .auth import signed_in_phone
from .services.connection import engine
from .services.book_access import require_book_access
from .services.ledger_report import build_customers_pdf

router = APIRouter(prefix="/api/books/{book_id}/customers", tags=["customers"])
customer_fields = (customers.c.id, customers.c.name, customers.c.phone)


class CustomerDetails(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    phone: str = Field(max_length=32)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, phone: str) -> str:
        normalized = re.sub(r"[\s()-]", "", phone)
        if not re.fullmatch(r"\+?[0-9]{7,15}", normalized):
            raise ValueError("Enter a phone number with 7 to 15 digits.")
        return normalized


def read_customers(connection, book_id):
    balances = select(
        transactions.c.customer_id,
        func.sum(transaction_delta).label("balance_paise"),
        func.max(transactions.c.created_at).label("last_transaction_at"),
    ).join(customers, customers.c.id == transactions.c.customer_id).where(
        customers.c.book_id == book_id
    ).group_by(transactions.c.customer_id).subquery()
    query = select(
        *customer_fields,
        func.coalesce(balances.c.balance_paise, 0).label("balance_paise"),
        balances.c.last_transaction_at,
    ).outerjoin(balances, balances.c.customer_id == customers.c.id).where(
        customers.c.book_id == book_id
    ).order_by(
        customers.c.name, customers.c.id
    )
    rows = connection.execute(query).mappings().all()
    return [dict(row, balance_paise=int(row["balance_paise"])) for row in rows]

@router.get("")
def list_customers(book_id: int, response: Response, phone: str = Depends(signed_in_phone)):
    with engine.connect() as connection:
        require_book_access(connection, book_id, phone)
        rows = read_customers(connection, book_id)
    response.headers["Cache-Control"] = "no-store"
    return rows


@router.get("/report.pdf", response_class=Response, responses={
    200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}
})
def download_customers_report(book_id: int, phone: str = Depends(signed_in_phone)):
    with engine.connect() as connection:
        book = require_book_access(connection, book_id, phone, permission="download_report")
        rows = read_customers(connection, book_id)
    return Response(
        build_customers_pdf(book, rows), media_type="application/pdf",
        headers={"Cache-Control": "no-store",
                 "Content-Disposition": f'attachment; filename="book-{book_id}-customers.pdf"'},
    )


def insert_customer(connection: Connection, book_id: int, data: CustomerDetails):
    query = insert(customers).values(book_id=book_id, **data.model_dump()).returning(*customer_fields)
    return dict(connection.execute(query).mappings().one())


@router.post("", status_code=201)
def create_customer(
    book_id: int, data: CustomerDetails, response: Response, phone: str = Depends(signed_in_phone)
):
    with engine.begin() as connection:
        require_book_access(connection, book_id, phone, permission="add_customers")
        customer = insert_customer(connection, book_id, data)
    response.headers["Cache-Control"] = "no-store"
    return customer
