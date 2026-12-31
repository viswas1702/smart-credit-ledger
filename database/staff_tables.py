from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .book_tables import metadata


class Base(DeclarativeBase):
    metadata = metadata


class StaffAccess(Base):
    __tablename__ = "book_staff"

    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"), primary_key=True)
    phone: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    add_customers: Mapped[bool] = mapped_column(Boolean, default=False)
    credit: Mapped[bool] = mapped_column(Boolean, default=False)
    payment: Mapped[bool] = mapped_column(Boolean, default=False)
    download_report: Mapped[bool] = mapped_column(Boolean, default=False)
