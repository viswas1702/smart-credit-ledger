from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, StringConstraints
from sqlalchemy import insert, select

from database.book_tables import books

from .auth import signed_in_phone
from .services.connection import engine

router = APIRouter(prefix="/api/books", tags=["books"])
book_fields = (books.c.id, books.c.business_name, books.c.location)


class NewBook(BaseModel):
    business_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)] | None = None


@router.get("")
def list_books(response: Response, phone: str = Depends(signed_in_phone)):
    query = select(*book_fields).where(books.c.owner_phone == phone).order_by(books.c.id)
    with engine.connect() as connection:
        results = connection.execute(query).mappings().all()
    response.headers["Cache-Control"] = "no-store"
    return [dict(book) for book in results]


@router.post("", status_code=201)
def create_book(data: NewBook, response: Response, phone: str = Depends(signed_in_phone)):
    query = insert(books).values(
        owner_phone=phone,
        business_name=data.business_name,
        location=data.location or None,
    ).returning(*book_fields)
    with engine.begin() as connection:
        book = connection.execute(query).mappings().one()
    response.headers["Cache-Control"] = "no-store"
    return dict(book)
