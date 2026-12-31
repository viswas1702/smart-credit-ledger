import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, inspect, select
from sqlalchemy.exc import IntegrityError

from backend.migrate_idempotency import migrate


def test_existing_transactions_survive_repeatable_migration():
    engine = create_engine("sqlite://")
    old = Table("transactions", MetaData(), Column("id", Integer, primary_key=True),
                Column("customer_id", Integer), Column("type", String), Column("amount", Integer))
    with engine.begin() as connection:
        old.metadata.create_all(connection)
        connection.execute(old.insert().values(customer_id=1, type="credit", amount=500))
        migrate(connection)
        migrate(connection)
        updated = Table("transactions", MetaData(), autoload_with=connection)
        assert connection.execute(select(updated)).mappings().one()["idempotency_key"] is None
        assert inspect(connection).get_table_names() == ["transactions"]
        connection.execute(updated.insert().values(customer_id=1, amount=500, idempotency_key="key"))
        connection.execute(updated.insert().values(customer_id=2, amount=500, idempotency_key="key"))
        with pytest.raises(IntegrityError):
            with connection.begin_nested():
                connection.execute(updated.insert().values(customer_id=1, amount=500, idempotency_key="key"))
    engine.dispose()
