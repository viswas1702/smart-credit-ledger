from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Integer, String, Table

from .book_tables import books, metadata

customers = Table(
    "customers",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("book_id", ForeignKey(books.c.id), nullable=False, index=True),
    Column("name", String(120), nullable=False),
    Column("phone", String(16), nullable=False),
    Column("balance_paise", BigInteger, nullable=False, server_default="0"),
    Column("last_transaction_at", DateTime(timezone=True)),
)
