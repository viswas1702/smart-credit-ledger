import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .auth import router as auth_router
from .books import router as books_router
from .chat import router as chat_router
from .customers import router as customers_router
from .ledger import router as ledger_router
from .staff import router as staff_router
from .services.connection import engine

app = FastAPI(title="smart-credit-ledger")
app.include_router(auth_router)
app.include_router(books_router)
app.include_router(chat_router)
app.include_router(customers_router)
app.include_router(ledger_router)
app.include_router(staff_router)

frontend_url = os.getenv("FRONTEND_URL", "").strip().rstrip("/")
if frontend_url:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[frontend_url],
        allow_methods=["*"],
        allow_headers=["Content-Type", "Authorization", "Idempotency-Key"],
    )


@app.get("/")
def root():
    return {"message": "smart-credit-ledger API is running"}


@app.get("/api/health")
def health():
    try:
        with engine.connect() as connection:
            connection.scalar(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="Database unavailable") from error
    return {"status": "ok"}
