from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, inspect, select

from backend.migrate_business_type import migrate


def test_migration_preserves_books_and_can_run_twice():
    engine = create_engine("sqlite://")
    metadata = MetaData()
    old_books = Table("books", metadata,
                      Column("id", Integer, primary_key=True),
                      Column("business_name", String(120)))
    with engine.begin() as connection:
        metadata.create_all(connection)
        connection.execute(old_books.insert().values(business_name="Existing shop"))
        migrate(connection)
        migrate(connection)
        updated = Table("books", MetaData(), autoload_with=connection)
        row = connection.execute(select(updated)).mappings().one()
        assert row["business_name"] == "Existing shop"
        assert row["business_type"] is None
        assert inspect(connection).get_columns("books")[-1]["nullable"]
