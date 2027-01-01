from fastapi import HTTPException
from sqlalchemy import exists, or_, select

from database.book_tables import books
from database.staff_tables import StaffAccess

book_fields = (books.c.id, books.c.business_name, books.c.location, books.c.business_type)
permissions = ("add_customers", "credit", "payment", "download_report")
permission_labels = {"add_customers": "add customers", "credit": "give credit",
                     "payment": "record payments", "download_report": "download reports"}


def visible_books(phone):
    return or_(books.c.owner_phone == phone, exists(select(StaffAccess.book_id).where(
        StaffAccess.book_id == books.c.id, StaffAccess.phone == phone,
    )))


def books_with_access(phone):
    owner = books.c.owner_phone == phone
    flags = [getattr(StaffAccess, key) for key in permissions]
    return (
        select(*book_fields, owner.label("is_owner"), *flags)
        .select_from(books)
        .outerjoin(StaffAccess, (StaffAccess.book_id == books.c.id) & (StaffAccess.phone == phone))
        .where(or_(owner, StaffAccess.book_id.is_not(None)))
    )


def format_book(row):
    book = dict(row)
    flags = {key: book.pop(key) for key in permissions}
    book["permissions"] = dict.fromkeys(permissions, True) if book["is_owner"] else flags
    return book


def require_book_access(connection, book_id, phone, *, permission=None, owner_only=False):
    query = books_with_access(phone).where(books.c.id == book_id)
    row = connection.execute(query).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Book not found.")
    book = format_book(row)
    if owner_only and not book["is_owner"]:
        raise HTTPException(403, "Only the book owner can manage staff access.")
    if permission and not book["permissions"][permission]:
        raise HTTPException(403, f"You do not have permission to {permission_labels[permission]} in this book. Ask the book owner to update your access.")
    return book
