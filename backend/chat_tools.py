from datetime import date, datetime, time, timedelta, timezone
from difflib import SequenceMatcher
from unicodedata import normalize
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import func, or_, select

from database.book_tables import books
from database.customer_tables import customers
from database.transaction_tables import transaction_delta, transactions

from .books import book_fields
from .services.connection import engine
from .services.book_access import require_book_access, visible_books

india_time = timezone(timedelta(hours=5, minutes=30))
page_size = 20
record_id = Annotated[int, Field(gt=0, le=2_147_483_647)]
search_text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Page(ToolInput):
    offset: int = Field(default=0, ge=0, le=100_000)


class BookSearch(Page):
    query: search_text | None = None


class CustomerSearch(Page):
    query: search_text | None = None
    book_id: record_id | None = None


class BookRef(ToolInput):
    book_id: record_id


class CustomerRef(BookRef):
    customer_id: record_id


class OutstandingSearch(Page):
    book_id: record_id | None = None


class TransactionSearch(Page):
    book_id: record_id | None = None
    customer_id: record_id | None = None
    type: Literal["credit", "payment"] | None = None
    amount_paise: int | None = Field(default=None, gt=0, le=9_999_999_999)
    from_date: date | None = Field(default=None, ge=date(1900, 1, 1), description="First date inclusive in India time")
    to_date: date | None = Field(default=None, ge=date(1900, 1, 1), description="Last date inclusive in India time")


def paged(connection, statement, offset):
    rows = connection.execute(statement.offset(offset).limit(page_size + 1)).mappings().all()
    return {
        "items": [dict(row) for row in rows[:page_size]],
        "next_offset": offset + page_size if len(rows) > page_size else None,
    }


def voice_book_names(phone):
    query = select(books.c.business_name).where(visible_books(phone)).distinct().order_by(
        books.c.business_name
    ).limit(80)
    with engine.connect() as connection:
        return list(connection.scalars(query))


def name_key(value):
    return "".join(letter for letter in normalize("NFKD", value.casefold()) if letter.isalnum())


def similar_names(query, candidates):
    key = name_key(query)
    if len(key) < 4 or not any(letter.isalpha() for letter in key):
        return []
    scored = []
    for row in candidates:
        score = SequenceMatcher(None, key, name_key(row["name"])).ratio()
        if score >= 0.70:
            scored.append((score, dict(row)))
    scored.sort(key=lambda item: (-item[0], item[1]["name"]))
    return [row for _, row in scored[:3]]


def list_books(connection, data, phone):
    statement = select(*book_fields).where(visible_books(phone)).order_by(books.c.business_name, books.c.id)
    if not data.query:
        return paged(connection, statement, data.offset)
    result = paged(connection, statement.where(books.c.business_name.icontains(data.query, autoescape=True)), data.offset)
    if not result["items"] and data.offset == 0:
        candidates = connection.execute(statement.limit(500)).mappings().all()
        key = name_key(data.query)
        formatted_matches = [dict(row) for row in candidates if key and name_key(row["business_name"]) == key]
        if formatted_matches:
            result["items"] = formatted_matches[:page_size]
        else:
            result["suggestions"] = similar_names(data.query, ({"name": row["business_name"]} for row in candidates))
    return result


def customer_rows(phone, book_id):
    statement = select(
        customers.c.id.label("customer_id"),
        customers.c.name,
        func.substr(customers.c.phone, func.length(customers.c.phone) - 3).label("phone_last_four"),
        books.c.id.label("book_id"),
        books.c.business_name,
    ).join(books, books.c.id == customers.c.book_id).where(visible_books(phone))
    if book_id is not None:
        statement = statement.where(books.c.id == book_id)
    return statement


def search_customers(connection, data, phone):
    statement = customer_rows(phone, data.book_id).order_by(customers.c.name, books.c.business_name, customers.c.id)
    if not data.query:
        if data.book_id is None:
            raise HTTPException(422, "Provide a customer name, phone number, or book ID.")
        require_book_access(connection, data.book_id, phone)
        return paged(connection, statement, data.offset)
    normalized_phone = "".join(char for char in data.query if char.isascii() and char.isdigit())
    match = customers.c.name.icontains(data.query, autoescape=True)
    if normalized_phone and all(char in "0123456789+ ()-" for char in data.query):
        match = or_(match, customers.c.phone.contains(normalized_phone, autoescape=True))
    result = paged(connection, statement.where(match), data.offset)
    if not result["items"] and data.offset == 0 and any(letter.isalpha() for letter in data.query):
        candidates = statement.with_only_columns(
            customers.c.name, books.c.business_name,
            func.substr(customers.c.phone, func.length(customers.c.phone) - 3).label("phone_last_four"),
        ).limit(500)
        result["suggestions"] = similar_names(data.query, connection.execute(candidates).mappings())
    return result


def customer_balances(entries):
    return entries.add_columns(
        func.coalesce(func.sum(transaction_delta), 0).label("balance_paise")
    ).outerjoin(transactions, transactions.c.customer_id == customers.c.id).group_by(customers.c.id, books.c.id)


def get_book_summary(connection, data, phone):
    book = require_book_access(connection, data.book_id, phone)
    balances = customer_balances(customer_rows(phone, data.book_id)).subquery()
    summary = connection.execute(select(
        func.count().label("customer_count"),
        func.count().filter(balances.c.balance_paise > 0).label("customers_with_balance"),
        func.coalesce(func.sum(balances.c.balance_paise).filter(balances.c.balance_paise > 0), 0).label(
            "outstanding_paise"
        ),
    )).mappings().one()
    return {"book_id": data.book_id, "business_name": book["business_name"], **{
        key: int(value) for key, value in summary.items()
    }}


def list_outstanding_customers(connection, data, phone):
    balances = customer_balances(customer_rows(phone, data.book_id)).subquery()
    statement = select(balances).where(balances.c.balance_paise > 0).order_by(
        balances.c.balance_paise.desc(), balances.c.customer_id
    )
    result = paged(connection, statement, data.offset)
    for row in result["items"]:
        row["balance_paise"] = int(row["balance_paise"])
    return result


def get_customer_balance(connection, data, phone):
    statement = customer_balances(customer_rows(phone, data.book_id)).where(customers.c.id == data.customer_id)
    row = connection.execute(statement).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Customer not found in that book.")
    return dict(row, balance_paise=int(row["balance_paise"]))


def list_transactions(connection, data, phone):
    statement = select(
        transactions.c.id, transactions.c.type, transactions.c.amount.label("amount_paise"),
        transactions.c.created_at, customers.c.name.label("customer_name"), books.c.business_name,
    ).join(customers, customers.c.id == transactions.c.customer_id).join(
        books, books.c.id == customers.c.book_id
    ).where(visible_books(phone))
    context = {}
    if data.book_id is not None:
        book = require_book_access(connection, data.book_id, phone)
        context = {"book_id": data.book_id, "business_name": book["business_name"]}
        statement = statement.where(books.c.id == data.book_id)
    if data.customer_id is not None:
        if data.book_id is None:
            raise HTTPException(422, "Include the customer's book ID.")
        context = get_customer_balance(connection, data, phone)
        statement = statement.where(customers.c.id == data.customer_id)
    if data.type:
        statement = statement.where(transactions.c.type == data.type)
    if data.amount_paise is not None:
        statement = statement.where(transactions.c.amount == data.amount_paise)
    if data.from_date and data.to_date and data.from_date > data.to_date:
        raise HTTPException(422, "The start date must be on or before the end date.")
    if data.from_date:
        start = datetime.combine(data.from_date, time.min, india_time).astimezone(timezone.utc)
        statement = statement.where(transactions.c.created_at >= start)
    if data.to_date and data.to_date < date.max:
        end = datetime.combine(data.to_date + timedelta(days=1), time.min, india_time).astimezone(timezone.utc)
        statement = statement.where(transactions.c.created_at < end)

    matches = statement.subquery()
    totals = connection.execute(select(
        func.count().label("transaction_count"),
        func.coalesce(func.sum(matches.c.amount_paise).filter(matches.c.type == "credit"), 0).label("credits_paise"),
        func.coalesce(func.sum(matches.c.amount_paise).filter(matches.c.type == "payment"), 0).label("payments_paise"),
    )).mappings().one()
    return {
        **context,
        **{key: int(value) for key, value in totals.items()},
        **paged(connection, select(matches).order_by(matches.c.created_at.desc(), matches.c.id.desc()), data.offset),
    }


tools = {
    "list_books": (BookSearch, list_books, "List accessible books or search by name. Suggestions are unconfirmed."),
    "search_customers": (
        CustomerSearch, search_customers, "Find customers by name or phone across owned books, or list all customers in one book by supplying only its ID."
    ),
    "get_book_summary": (BookRef, get_book_summary, "Get the exact total outstanding and customer counts for a book."),
    "list_outstanding_customers": (
        OutstandingSearch, list_outstanding_customers, "List positive balances largest first, optionally within one book."
    ),
    "get_customer_balance": (CustomerRef, get_customer_balance, "Get a customer's current balance in whole paise."),
    "list_transactions": (
        TransactionSearch, list_transactions,
        "Find transactions across owned books or in one book. Include the book ID with a customer ID. "
        "Filter by type, exact paise or inclusive dates. Includes totals "
        "across all matches before pagination."
    ),
}
tool_declarations = [
    {"name": name, "description": description, "parametersJsonSchema": model.model_json_schema()}
    for name, (model, _, description) in tools.items()
]


def run_tool(name, arguments, phone):
    tool = tools.get(name)
    if tool is None:
        return {"error": "Unknown tool."}
    model, execute, _ = tool
    try:
        data = model.model_validate(arguments)
    except ValidationError as error:
        return {"error": "Invalid arguments.", "fields": [
            {"field": ".".join(map(str, item["loc"])), "reason": item["msg"]} for item in error.errors()
        ]}
    try:
        with engine.connect() as connection:
            result = execute(connection, data, phone)
            if name == "list_books":
                for book in result["items"]:
                    access = require_book_access(connection, book["id"], phone)
                    book.update(is_owner=access["is_owner"], permissions=access["permissions"])
            return result
    except HTTPException as error:
        return {"error": error.detail}
