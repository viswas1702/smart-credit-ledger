from sqlalchemy import Column, ForeignKey, Integer, String, Table

from .book_tables import books, metadata

customers = Table(
    "customers",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("book_id", ForeignKey(books.c.id), nullable=False, index=True),
    Column("name", String(120), nullable=False),
    Column("phone", String(16), nullable=False),
)
