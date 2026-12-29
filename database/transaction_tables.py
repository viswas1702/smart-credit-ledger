from sqlalchemy import BigInteger, CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Table, func

from .customer_tables import customers, metadata

transactions = Table(
    "transactions",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("customer_id", ForeignKey(customers.c.id), nullable=False, index=True),
    Column("type", String(7), nullable=False),
    Column("amount", BigInteger, nullable=False, comment="Amount in whole paise"),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    CheckConstraint("type IN ('credit', 'payment')", name="transactions_valid_type"),
    CheckConstraint("amount > 0", name="transactions_positive_amount"),
)
