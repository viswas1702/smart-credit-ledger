import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import Connection, insert, select, update

from database.book_tables import books
from database.customer_tables import customers

from .auth import signed_in_phone
from .services.connection import engine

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


def require_owned_book(connection: Connection, book_id: int, owner_phone: str) -> None:
    book = connection.scalar(select(books.c.id).where(
        books.c.id == book_id, books.c.owner_phone == owner_phone
    ))
    if book is None:
        raise HTTPException(404, "Book not found.")


@router.get("")
def list_customers(book_id: int, response: Response, phone: str = Depends(signed_in_phone)):
    with engine.connect() as connection:
        require_owned_book(connection, book_id, phone)
        query = select(*customer_fields).where(customers.c.book_id == book_id).order_by(
            customers.c.name, customers.c.id
        )
        rows = connection.execute(query).mappings().all()
    response.headers["Cache-Control"] = "no-store"
    return [dict(row) for row in rows]


@router.post("", status_code=201)
def create_customer(
    book_id: int, data: CustomerDetails, response: Response, phone: str = Depends(signed_in_phone)
):
    with engine.begin() as connection:
        require_owned_book(connection, book_id, phone)
        query = insert(customers).values(book_id=book_id, **data.model_dump()).returning(*customer_fields)
        row = connection.execute(query).mappings().one()
    response.headers["Cache-Control"] = "no-store"
    return dict(row)


@router.put("/{customer_id}")
def update_customer(
    book_id: int,
    customer_id: int,
    data: CustomerDetails,
    response: Response,
    phone: str = Depends(signed_in_phone),
):
    with engine.begin() as connection:
        require_owned_book(connection, book_id, phone)
        query = update(customers).where(
            customers.c.id == customer_id, customers.c.book_id == book_id
        ).values(**data.model_dump()).returning(*customer_fields)
        row = connection.execute(query).mappings().one_or_none()
        if row is None:
            raise HTTPException(404, "Customer not found.")
    response.headers["Cache-Control"] = "no-store"
    return dict(row)
