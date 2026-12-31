import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.staff_tables import StaffAccess
from .auth import signed_in_phone
from .services.book_access import permissions, require_book_access
from .services.connection import engine

router = APIRouter(prefix="/api/books/{book_id}/staff", tags=["staff"])


class StaffPermissions(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    add_customers: bool = False
    credit: bool = False
    payment: bool = False
    download_report: bool = False


class StaffDetails(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    phone: str = Field(max_length=24)
    permissions: StaffPermissions = Field(default_factory=StaffPermissions)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value):
        compact = re.sub(r"[\s()-]", "", value)
        if re.fullmatch(r"[6-9]\d{9}", compact):
            compact = "+91" + compact
        if not re.fullmatch(r"\+[1-9]\d{7,14}", compact):
            raise ValueError("Use a country code or a ten-digit Indian mobile number.")
        return compact


def details(staff):
    return {"name": staff.name, "phone": staff.phone,
            "permissions": {key: getattr(staff, key) for key in permissions}}


@router.get("")
def list_staff(book_id: int, response: Response, phone: str = Depends(signed_in_phone)):
    with engine.connect() as connection:
        require_book_access(connection, book_id, phone, owner_only=True)
        with Session(bind=connection) as session:
            result = [details(staff) for staff in session.scalars(
                select(StaffAccess).where(StaffAccess.book_id == book_id).order_by(StaffAccess.name, StaffAccess.phone)
            )]
    response.headers["Cache-Control"] = "no-store"
    return result


def save_staff(book_id, data, owner_phone, *, existing_phone=None):
    with engine.begin() as connection:
        require_book_access(connection, book_id, owner_phone, owner_only=True)
        if data.phone == owner_phone:
            raise HTTPException(422, "The book owner already has full access.")
        if existing_phone is not None and existing_phone != data.phone:
            raise HTTPException(422, "Remove and re-add staff to change their phone number.")
        with Session(bind=connection) as session:
            staff = session.get(StaffAccess, (book_id, data.phone))
            if existing_phone is None:
                if staff is not None:
                    raise HTTPException(409, "This staff member already has access.")
                staff = StaffAccess(book_id=book_id, phone=data.phone)
                session.add(staff)
            elif staff is None:
                raise HTTPException(404, "Staff member not found.")
            staff.name = data.name
            for key, value in data.permissions.model_dump().items():
                setattr(staff, key, value)
            try:
                session.flush()
            except IntegrityError:
                raise HTTPException(409, "This staff member already has access.") from None
            return details(staff)


@router.post("", status_code=201)
def add_staff(book_id: int, data: StaffDetails, response: Response, phone: str = Depends(signed_in_phone)):
    result = save_staff(book_id, data, phone)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.put("/{staff_phone}")
def edit_staff(book_id: int, staff_phone: str, data: StaffDetails, response: Response,
               phone: str = Depends(signed_in_phone)):
    result = save_staff(book_id, data, phone, existing_phone=staff_phone)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.delete("/{staff_phone}", status_code=204)
def remove_staff(book_id: int, staff_phone: str, phone: str = Depends(signed_in_phone)):
    with engine.begin() as connection:
        require_book_access(connection, book_id, phone, owner_only=True)
        with Session(bind=connection) as session:
            staff = session.get(StaffAccess, (book_id, staff_phone))
            if staff:
                session.delete(staff)
                session.flush()
    return Response(status_code=204)
