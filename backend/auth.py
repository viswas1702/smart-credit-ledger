import os
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import delete, func, insert, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert

from database.auth_tables import sessions, users

from .services.connection import engine
from .services.phone_email import exchange_token, verified_phone

router = APIRouter(prefix="/api/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)


def token_hash(token):
    return sha256(token.encode()).hexdigest()


def create_session(phone):
    token = token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    with engine.begin() as connection:
        connection.execute(postgres_insert(users).values(phone=phone).on_conflict_do_nothing())
        connection.execute(delete(sessions).where(sessions.c.expires_at <= func.now()))
        connection.execute(insert(sessions).values(
            token_hash=token_hash(token), phone=phone, expires_at=expires_at
        ))
    return token


def find_session(digest):
    with engine.connect() as connection:
        return connection.scalar(select(sessions.c.phone).where(
            sessions.c.token_hash == digest,
            sessions.c.expires_at > func.now(),
        ))


def delete_session(digest):
    with engine.begin() as connection:
        connection.execute(delete(sessions).where(sessions.c.token_hash == digest))


class PhoneEmailRequest(BaseModel, extra="forbid"):
    user_json_url: str = Field(max_length=300)


class TokenRequest(BaseModel, extra="forbid"):
    access_token: SecretStr = Field(min_length=1, max_length=4096)


@router.post("/phone-email/token")
def phone_email_token(data: TokenRequest, request: Request, response: Response):
    client_id = os.getenv("PHONE_EMAIL_CLIENT_ID", "").strip()
    origin = os.getenv("FRONTEND_URL", "").strip().rstrip("/")
    if not client_id or not origin.startswith("https://"):
        raise HTTPException(503, "Phone sign-in is not configured.")
    if request.headers.get("origin") != origin:
        raise HTTPException(403, "Unexpected sign-in origin.")
    token = data.access_token.get_secret_value()
    if not token.isascii() or not token.isprintable() or " " in token:
        raise HTTPException(400, "Invalid verification token.")
    phone = exchange_token(token, client_id)
    response.headers["Cache-Control"] = "no-store"
    return {"token": create_session(phone), "phone": phone}


@router.post("/phone-email", include_in_schema=False)
def phone_email_login(data: PhoneEmailRequest, request: Request, response: Response):
    client_id = os.getenv("PHONE_EMAIL_LOCAL_CLIENT_ID")
    if (os.getenv("PHONE_EMAIL_CLIENT_ID") or not client_id or not request.client
            or request.client.host not in ("127.0.0.1", "::1")
            or request.url.hostname not in ("localhost", "127.0.0.1")
            or request.headers.get("origin") not in (
                "http://localhost:5173", "http://127.0.0.1:5173"
            )):
        raise HTTPException(404, "Not found")
    phone = verified_phone(data.user_json_url, client_id)
    response.headers["Cache-Control"] = "no-store"
    return {"token": create_session(phone), "phone": phone}


def session_hash(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials is None or len(credentials.credentials) != 43:
        raise HTTPException(401, "Sign in required.", headers={"WWW-Authenticate": "Bearer"})
    return token_hash(credentials.credentials)


def signed_in_phone(digest: str = Depends(session_hash)):
    phone = find_session(digest)
    if phone is None:
        raise HTTPException(401, "Session expired. Sign in again.")
    return phone


@router.get("/me")
def current_user(response: Response, phone: str = Depends(signed_in_phone)):
    response.headers["Cache-Control"] = "no-store"
    return {"phone": phone}


@router.post("/logout", status_code=204)
def logout(digest: str = Depends(session_hash)):
    delete_session(digest)
