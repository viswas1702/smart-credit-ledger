from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import Connection

from .books import NewBook, insert_book
from .customers import CustomerDetails, insert_customer
from .services.book_access import require_book_access
from .ledger import NewTransaction, balance_after, insert_transaction, ledger_balance, require_customer
from .services.connection import engine

max_changes = 12
record_reference = (
    Annotated[int, Field(strict=True, gt=0, le=2_147_483_647)]
    | Annotated[str, StringConstraints(pattern=r"^new:[1-9][0-9]?$")]
)


class CreateBook(NewBook):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["book"]


class AddCustomer(CustomerDetails):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["customer"]
    book_id: record_reference


class RecordTransaction(NewTransaction):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["transaction"]
    book_id: record_reference
    customer_id: record_reference


Change = Annotated[CreateBook | AddCustomer | RecordTransaction, Field(discriminator="kind")]


class ChangePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    steps: list[Change] = Field(min_length=1, max_length=max_changes)


class ChangePreview(BaseModel):
    plan: ChangePlan
    previews: list[str]


plan_tool = {
    "name": "prepare_changes",
    "description": (
        "Preview all requested changes in their requested order. Include every write in one steps array. "
        "Use a numeric ID from a lookup for existing records. To use a record created earlier in this same array, "
        "use its 1-based step reference such as new:1 for book_id or new:2 for customer_id. "
        "This only prepares a preview. The user must confirm it separately."
    ),
    "parametersJsonSchema": {
        "type": "object",
        "required": ["steps"],
        "properties": {"steps": {
            "type": "array", "minItems": 1, "maxItems": max_changes,
            "items": {
                "type": "object", "required": ["kind"],
                "properties": {
                    "kind": {"type": "string", "enum": ["book", "customer", "transaction"]},
                    "business_name": {"type": "string", "description": "Required only for kind book."},
                    "location": {"type": "string", "description": "Optional for kind book."},
                    "book_id": {
                        "anyOf": [{"type": "integer"}, {"type": "string"}],
                        "description": "Required for customer and transaction. Use an owned book ID or new:<step>.",
                    },
                    "name": {"type": "string", "description": "Required for kind customer."},
                    "phone": {"type": "string", "description": "Required for kind customer."},
                    "customer_id": {
                        "anyOf": [{"type": "integer"}, {"type": "string"}],
                        "description": "Required for transaction. Use an owned customer ID or new:<step>.",
                    },
                    "type": {"type": "string", "enum": ["credit", "payment"],
                             "description": "Required for kind transaction."},
                    "amount": {"type": "integer", "description": "Whole paise, required for transaction. Rs 500 is 50000."},
                },
            },
        }},
    },
}


def money(paise):
    rupees, remainder = divmod(abs(paise), 100)
    return f"{'-' if paise < 0 else ''}₹{rupees:,}.{remainder:02d}"


def combine_plans(previous: ChangePlan | None, next_plan: ChangePlan) -> ChangePlan:
    if previous is None:
        return next_plan
    offset = len(previous.steps)
    if offset + len(next_plan.steps) > max_changes:
        raise HTTPException(422, f"Prepare at most {max_changes} changes at once.")

    rebased = []
    for step in next_plan.steps:
        updates = {
            field: f"new:{int(reference[4:]) + offset}"
            for field in ("book_id", "customer_id")
            if isinstance(reference := getattr(step, field, None), str)
        }
        rebased.append(step.model_copy(update=updates))
    return ChangePlan(steps=[*previous.steps, *rebased])


def process_plan(connection: Connection, plan: ChangePlan, phone: str, *, save: bool) -> list[str]:
    book_records = {}
    customer_records = {}
    balances = {}
    descriptions = []

    if save:
        # Lock existing customers in a consistent order across concurrent batches.
        targets = {
            (step.customer_id, step.book_id) for step in plan.steps
            if isinstance(step, RecordTransaction) and isinstance(step.customer_id, int)
            and isinstance(step.book_id, int)
        }
        for customer_id, book_id in sorted(targets):
            require_book_access(connection, book_id, phone)
            require_customer(connection, book_id, customer_id, lock=True)

    def get_book(reference, permission=None):
        if permission and isinstance(reference, int):
            require_book_access(connection, reference, phone, permission=permission)
        if reference not in book_records:
            if isinstance(reference, str):
                raise HTTPException(422, "A book reference must point to an earlier create-book step.")
            book_records[reference] = dict(require_book_access(connection, reference, phone), id=reference)
        return book_records[reference]

    def get_customer(reference, book_reference, book):
        if reference not in customer_records:
            if isinstance(reference, str) or isinstance(book_reference, str):
                raise HTTPException(422, "A customer in a new book must point to an earlier add-customer step.")
            customer_records[reference] = dict(
                require_customer(connection, book["id"], reference), id=reference, book_ref=book_reference
            )
        customer = customer_records[reference]
        if customer["book_ref"] != book_reference:
            raise HTTPException(404, "Customer not found in that book.")
        return customer

    for number, step in enumerate(plan.steps, 1):
        reference = f"new:{number}"
        if isinstance(step, CreateBook):
            book = insert_book(connection, step, phone) if save else {"business_name": step.business_name}
            book_records[reference] = book
            description = f"Create book ‘{step.business_name}’."
            if step.location:
                description += f" Location: {step.location}."
        elif isinstance(step, AddCustomer):
            book = get_book(step.book_id, "add_customers")
            body = CustomerDetails(name=step.name, phone=step.phone)
            customer = insert_customer(connection, book["id"], body) if save else body.model_dump()
            customer_records[reference] = dict(customer, book_ref=step.book_id)
            description = f"Add {step.name} ({step.phone}) to ‘{book['business_name']}’."
        else:
            book = get_book(step.book_id, step.type)
            customer = get_customer(step.customer_id, step.book_id, book)
            if step.customer_id not in balances:
                balances[step.customer_id] = ledger_balance(connection, customer["id"]) if isinstance(
                    step.customer_id, int
                ) else 0
            before = balances[step.customer_id]
            try:
                after = balance_after(before, step)
            except HTTPException as error:
                raise HTTPException(error.status_code, f"Step {number}. {error.detail}") from None
            if save:
                insert_transaction(connection, customer["id"], step)
            balances[step.customer_id] = after
            balance_label = "Balance after entry" if save else "Estimated balance after entry"
            description = (
                f"Record {money(step.amount)} {step.type} for {customer['name']} "
                f"(phone ending {customer['phone'][-4:]}) in ‘{book['business_name']}’. "
                f"{balance_label} {money(after)}."
            )
        descriptions.append(description)
    return descriptions


def preview_changes(arguments, previous, phone):
    try:
        plan = combine_plans(previous, ChangePlan.model_validate(arguments))
        with engine.connect() as connection:
            return ChangePreview(plan=plan, previews=process_plan(connection, plan, phone, save=False))
    except ValidationError as error:
        return {"error": "Invalid changes.", "fields": [
            {"field": ".".join(map(str, item["loc"])), "reason": item["msg"]} for item in error.errors()
        ]}
    except HTTPException as error:
        return {"error": error.detail, "permission_denied": error.status_code == 403}
