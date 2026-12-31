from typing import Annotated
from enum import Enum

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, StringConstraints
from sqlalchemy import insert, select

from database.book_tables import books

from .auth import signed_in_phone
from .services.connection import engine
from .services.book_access import require_book_access, visible_books

router = APIRouter(prefix="/api/books", tags=["books"])
book_fields = (books.c.id, books.c.business_name, books.c.location, books.c.business_type)


class BusinessType(str, Enum):
    retailer = "Retailer"
    wholesaler = "Wholesaler"
    manufacturer = "Manufacturer"
    distributor = "Distributor"
    services = "Services"
    agriculture = "Agriculture"
    food = "Food & Hospitality"
    others = "Others"


class NewBook(BaseModel):
    business_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)] | None = None
    business_type: BusinessType | None = None


@router.get("")
def list_books(response: Response, phone: str = Depends(signed_in_phone)):
    query = select(*book_fields).where(visible_books(phone)).order_by(books.c.id)
    with engine.connect() as connection:
        results = connection.execute(query).mappings().all()
        result = [dict(book, **{field: access[field] for field in ("is_owner", "permissions")})
                  for book in results
                  for access in [require_book_access(connection, book["id"], phone)]]
    response.headers["Cache-Control"] = "no-store"
    return result


def insert_book(connection, data: NewBook, phone: str):
    query = insert(books).values(
        owner_phone=phone,
        business_name=data.business_name,
        location=data.location or None,
        business_type=data.business_type.value if data.business_type else None,
    ).returning(*book_fields)
    book = dict(connection.execute(query).mappings().one())
    access = require_book_access(connection, book["id"], phone)
    return dict(book, is_owner=True, permissions=access["permissions"])


@router.post("", status_code=201)
def create_book(data: NewBook, response: Response, phone: str = Depends(signed_in_phone)):
    with engine.begin() as connection:
        book = insert_book(connection, data, phone)
    response.headers["Cache-Control"] = "no-store"
    return book
