from sqlalchemy import Column, DateTime, ForeignKey, MetaData, String, Table, func

metadata = MetaData()

users = Table(
    "auth_users",
    metadata,
    Column("phone", String(16), primary_key=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

sessions = Table(
    "auth_sessions",
    metadata,
    Column("token_hash", String(64), primary_key=True),
    Column("phone", ForeignKey(users.c.phone), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False, index=True),
)


