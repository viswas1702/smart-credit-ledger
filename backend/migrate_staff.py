"""Run python -m backend.migrate_staff before using staff access."""
from database.staff_tables import StaffAccess
from backend.services.connection import engine

if __name__ == "__main__":
    StaffAccess.__table__.create(engine, checkfirst=True)
    print("Staff schema is ready.")
