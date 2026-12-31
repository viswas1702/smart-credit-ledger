"""Run with python -m backend.migrate_business_type before starting the updated app."""
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Column, String, inspect

from backend.services.connection import engine
from database.book_tables import books


def migrate(connection):
    inspector = inspect(connection)
    if not inspector.has_table("books"):
        books.metadata.create_all(connection)
    elif "business_type" not in {column["name"] for column in inspector.get_columns("books")}:
        Operations(MigrationContext.configure(connection)).add_column(
            "books", Column("business_type", String(32), nullable=True)
        )


if __name__ == "__main__":
    with engine.begin() as connection:
        migrate(connection)
    print("Business type schema is ready.")
