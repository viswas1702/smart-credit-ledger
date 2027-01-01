"""Create or rebuild customer summaries from the ledger while writes are paused."""

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import BigInteger, Column, DateTime, func, inspect, select, update

from backend.services.connection import engine
from database.customer_tables import customers
from database.transaction_tables import transaction_delta, transactions


def migrate(connection):
    inspector = inspect(connection)
    if not inspector.has_table("customers") or not inspector.has_table("transactions"):
        raise RuntimeError("Create the customer and transaction tables before rebuilding balances.")

    columns = {column["name"] for column in inspector.get_columns("customers")}
    operations = Operations(MigrationContext.configure(connection))
    if "balance_paise" not in columns:
        operations.add_column("customers", Column("balance_paise", BigInteger, nullable=False, server_default="0"))
    if "last_transaction_at" not in columns:
        operations.add_column("customers", Column("last_transaction_at", DateTime(timezone=True)))

    # On a rebuild, wait for outstanding ledger writers before reading their entries.
    if connection.dialect.name == "postgresql":
        connection.execute(select(customers.c.id).order_by(customers.c.id).with_for_update()).close()

    totals = select(
        customers.c.id,
        func.coalesce(func.sum(transaction_delta), 0).label("balance"),
        func.max(transactions.c.created_at).label("latest"),
    ).outerjoin(transactions, transactions.c.customer_id == customers.c.id).group_by(customers.c.id).subquery()
    connection.execute(update(customers).where(customers.c.id == totals.c.id).values(
        balance_paise=totals.c.balance, last_transaction_at=totals.c.latest,
    ))


if __name__ == "__main__":
    with engine.begin() as connection:
        migrate(connection)
    print("Customer balances and latest transaction dates rebuilt from the ledger.")
