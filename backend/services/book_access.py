from fastapi import HTTPException
from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session

from database.book_tables import books
from database.staff_tables import StaffAccess

permissions = ("add_customers", "credit", "payment", "download_report")
permission_labels = {"add_customers": "add customers", "credit": "give credit",
                     "payment": "record payments", "download_report": "download reports"}


def visible_books(phone):
    return or_(books.c.owner_phone == phone, exists(select(StaffAccess.book_id).where(
        StaffAccess.book_id == books.c.id, StaffAccess.phone == phone,
    )))


def require_book_access(connection, book_id, phone, *, permission=None, owner_only=False):
    book = connection.execute(select(books).where(books.c.id == book_id)).mappings().one_or_none()
    if book is None:
        raise HTTPException(404, "Book not found.")
    owner = book["owner_phone"] == phone
    with Session(bind=connection) as session:
        staff = None if owner else session.get(StaffAccess, (book_id, phone))
        if not owner and staff is None:
            raise HTTPException(404, "Book not found.")
        access = {key: owner or bool(getattr(staff, key, False)) for key in permissions}
    if owner_only and not owner:
        raise HTTPException(403, "Only the book owner can manage staff access.")
    if permission and not access[permission]:
        raise HTTPException(403, f"You do not have permission to {permission_labels[permission]} in this book. Ask the book owner to update your access.")
    return dict(book, is_owner=owner, permissions=access)
