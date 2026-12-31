from sqlalchemy import BigInteger, CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Table, UniqueConstraint, case, func
from sqlalchemy.orm import DeclarativeBase

from .customer_tables import customers, metadata

transactions = Table(
    "transactions",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("customer_id", ForeignKey(customers.c.id), nullable=False, index=True),
    Column("type", String(7), nullable=False),
    Column("amount", BigInteger, nullable=False, comment="Amount in whole paise"),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("idempotency_key", String(64), nullable=True),
    UniqueConstraint("customer_id", "idempotency_key", name="uq_transactions_customer_submission"),
    CheckConstraint("type IN ('credit', 'payment')", name="transactions_valid_type"),
    CheckConstraint("amount > 0", name="transactions_positive_amount"),
)


transaction_delta = case((transactions.c.type == "credit", transactions.c.amount), else_=-transactions.c.amount)


class Base(DeclarativeBase):
    pass


class Transaction(Base):
    __table__ = transactions
