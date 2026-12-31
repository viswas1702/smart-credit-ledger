"""Add submission keys to the existing transactions table."""
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Column, String, inspect

from database.transaction_tables import transactions
from backend.services.connection import engine


def migrate(connection):
    inspector = inspect(connection)
    if not inspector.has_table("transactions"):
        transactions.metadata.create_all(connection)
        return
    operations = Operations(MigrationContext.configure(connection))
    if "idempotency_key" not in {column["name"] for column in inspector.get_columns("transactions")}:
        operations.add_column("transactions", Column("idempotency_key", String(64), nullable=True))
    unique_names = {item["name"] for item in inspect(connection).get_unique_constraints("transactions")}
    unique_names.update(item["name"] for item in inspect(connection).get_indexes("transactions"))
    if "uq_transactions_customer_submission" not in unique_names:
        operations.create_index("uq_transactions_customer_submission", "transactions",
                                ["customer_id", "idempotency_key"], unique=True)


if __name__ == "__main__":
    with engine.begin() as connection:
        migrate(connection)
    print("Transaction idempotency schema is ready.")
