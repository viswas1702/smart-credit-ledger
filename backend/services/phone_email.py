"""Phone.Email token exchange and the separate localhost widget."""

import json
import re
from email.utils import parsedate_to_datetime
from hashlib import sha256
from http.client import HTTPException as HTTPError, HTTPSConnection
from threading import Lock
from time import monotonic, time

import httpx2
from fastapi import HTTPException

MAX_AGE = 300
_used = {}
_lock = Lock()


def exchange_token(token, client_id):
    # Provider checks the token against our server-configured client ID.
    try:
        response = httpx2.post(
            "https://eapi.phone.email/getuser",
            files={"access_token": (None, token), "client_id": (None, client_id)},
            timeout=8, follow_redirects=False,
        )
        if response.status_code >= 500 or response.status_code == 429:
            raise HTTPException(503, "Phone.Email is unavailable. Try again later.")
        if response.status_code != 200:
            raise HTTPException(400, "Verification failed. Start again.")
        result = response.json()
    except (httpx2.HTTPError, ValueError):
        raise HTTPException(503, "Phone.Email is unavailable. Try again later.") from None
    if (not isinstance(result, dict) or result.get("error")
            or result.get("success") is False
            or str(result.get("client_id", client_id)) != client_id):
        raise HTTPException(400, "Invalid Phone.Email verification.")
    return normalize_phone(result.get("country_code"), result.get("phone_no"))


def normalize_phone(country_code, number):
    country = str(country_code).removeprefix("+")
    phone = "+" + country + str(number)
    if (not re.fullmatch(r"[1-9][0-9]{0,2}", country)
            or not re.fullmatch(r"\+[1-9][0-9]{7,14}", phone)):
        raise HTTPException(400, "Invalid verified phone number.")
    return phone


def fetch_result(filename):
    connection = HTTPSConnection("user.phone.email", timeout=8)
    try:
        connection.request("GET", "/" + filename, headers={"Accept": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise HTTPException(400, "Phone.Email verification failed. Start again.")
        # The provider guide does not promise a timestamp. Fail closed without one.
        modified = response.getheader("Last-Modified")
        if not modified:
            raise HTTPException(400, "Cannot confirm verification time. Start again.")
        age = time() - parsedate_to_datetime(modified).timestamp()
        if not -30 <= age <= MAX_AGE:
            raise HTTPException(400, "Phone.Email verification expired. Start again.")
        body = response.read(8193)
        if len(body) > 8192:
            raise ValueError
        return json.loads(body)
    except (OSError, HTTPError, ValueError, OverflowError, TypeError):
        raise HTTPException(503, "Phone.Email is unavailable. Try again later.") from None
    finally:
        connection.close()


def verified_phone(url, client_id):
    match = re.fullmatch(r"https://user\.phone\.email/(user_[A-Za-z0-9_-]{1,220}\.json)", url)
    if not match:
        raise HTTPException(400, "Invalid Phone.Email link.")
    result = fetch_result(match[1])
    if not isinstance(result, dict) or str(result.get("client_id", client_id)) != client_id:
        raise HTTPException(400, "Invalid Phone.Email verification.")
    phone = normalize_phone(result.get("user_country_code"), result.get("user_phone_number"))

    # Single-process development only. Do not retain the verification URL.
    digest = sha256(url.encode()).digest()
    with _lock:
        now = monotonic()
        for key, expiry in list(_used.items()):
            if expiry <= now:
                del _used[key]
        if digest in _used:
            raise HTTPException(409, "Verification already used. Start again.")
        _used[digest] = now + MAX_AGE + 30
    return phone
