import logging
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
from .services.phone_email import verified_phone

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger(__name__)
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
    user_json_url: SecretStr = Field(min_length=1, max_length=300)


@router.post("/phone-email")
def phone_email_login(data: PhoneEmailRequest, request: Request, response: Response):
    try:
        phone = verify_login(data.user_json_url.get_secret_value(), request)
    except HTTPException as error:
        # Only our fixed messages are safe to log, never the verification URL or provider body.
        logger.warning("Phone.Email sign-in failed (%s): %s", error.status_code, error.detail)
        raise
    response.headers["Cache-Control"] = "no-store"
    return {"token": create_session(phone), "phone": phone}


def verify_login(url, request):
    client_id = os.getenv("PHONE_EMAIL_CLIENT_ID", "").strip()
    origin = os.getenv("FRONTEND_URL", "").strip().rstrip("/")
    local = origin in ("http://localhost:5173", "http://127.0.0.1:5173")
    if local and (not request.client or request.client.host not in ("127.0.0.1", "::1")):
        raise HTTPException(403, "Local sign-in requires a local connection.")
    if not client_id or not (local or origin.startswith("https://")):
        raise HTTPException(503, "Phone sign-in is not configured.")
    if request.headers.get("origin") != origin:
        raise HTTPException(403, "Unexpected sign-in origin.")
    return verified_phone(url, client_id, require_client_id=not local)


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
