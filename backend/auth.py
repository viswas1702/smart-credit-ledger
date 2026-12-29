import os
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, insert, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from twilio.base.exceptions import TwilioRestException
from twilio.http.http_client import TwilioHttpClient
from twilio.rest import Client

from database.auth_tables import sessions, users

from .services.connection import engine

router = APIRouter(prefix="/api/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)
resend_seconds = 60


class PhoneRequest(BaseModel):
    phone: str = Field(pattern=r"^\+[1-9][0-9]{7,14}$")


class VerifyRequest(PhoneRequest):
    code: str = Field(pattern=r"^[0-9]{6}$")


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


def verify_service():
    account = os.getenv("TWILIO_ACCOUNT_SID")
    token = os.getenv("TWILIO_AUTH_TOKEN")
    service = os.getenv("TWILIO_VERIFY_SERVICE_SID")
    if not account or not token or not service:
        raise HTTPException(503, "SMS sign-in is unavailable.")

    client = Client(account, token, http_client=TwilioHttpClient(timeout=10))
    return client.verify.v2.services(service)


def provider_error(error, *, checking=False):
    if error.status == 429 or error.code in (60202, 60203, 60245):
        return HTTPException(429, "Too many attempts. Wait before trying again.")
    if checking and error.status == 404:
        return HTTPException(400, "Code expired or invalid. Request a new code.")
    return HTTPException(503, "SMS verification is unavailable. Try again shortly.")


@router.post("/otp", status_code=202)
def send_otp(data: PhoneRequest):
    service = verify_service()
    try:
        service.verifications.create(to=data.phone, channel="sms")
    except TwilioRestException as error:
        raise provider_error(error) from None
    except OSError:
        raise HTTPException(503, "SMS verification is unavailable. Try again shortly.") from None
    return {"resend_after": resend_seconds}


@router.post("/verify")
def verify_otp(data: VerifyRequest, response: Response):
    try:
        result = verify_service().verification_checks.create(to=data.phone, code=data.code)
    except TwilioRestException as error:
        raise provider_error(error, checking=True) from None
    except OSError:
        raise HTTPException(503, "SMS verification is unavailable. Try again shortly.") from None
    if result.status != "approved":
        raise HTTPException(400, "Incorrect code. Try again.")
    response.headers["Cache-Control"] = "no-store"
    return {"token": create_session(data.phone), "phone": data.phone}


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
