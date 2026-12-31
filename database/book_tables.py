from sqlalchemy import Column, ForeignKey, Integer, String, Table

from .auth_tables import metadata, users

books = Table(
    "books",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("owner_phone", ForeignKey(users.c.phone), nullable=False, index=True),
    Column("business_name", String(120), nullable=False),
    Column("location", String(240)),
    Column("business_type", String(32)),
)
