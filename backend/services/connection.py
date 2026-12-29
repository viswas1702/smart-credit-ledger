import os

from dotenv import load_dotenv
from sqlalchemy import create_engine


load_dotenv()
engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)


if __name__ == "__main__":
    from database.auth_tables import metadata

    metadata.create_all(engine)
