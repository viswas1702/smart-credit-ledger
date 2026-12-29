import logging
import os
from typing import Annotated, Literal
from urllib.parse import quote

import httpx2
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints, model_validator

from .auth import signed_in_phone

router = APIRouter(prefix="/api/chat", tags=["chat"], dependencies=[Depends(signed_in_phone)])
logger = logging.getLogger(__name__)
default_model = "gemini-3.5-flash-lite"


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16_000)]


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=13)

    @model_validator(mode="after")
    def validate_turns(self):
        if len(self.messages) % 2 == 0:
            raise ValueError("The last message must be from the user.")
        for index, message in enumerate(self.messages):
            if message.role != ("assistant" if index % 2 else "user"):
                raise ValueError("Messages must alternate between user and assistant.")
            if message.role == "user" and len(message.text) > 2_000:
                raise ValueError("User messages must be 2,000 characters or fewer.")
        return self


class ChatReply(BaseModel):
    reply: str


@router.post("", response_model=ChatReply)
async def chat(data: ChatRequest, response: Response):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(503, "AI chat is unavailable until a Gemini API key is configured.")

    model = os.getenv("GEMINI_MODEL", default_model).strip() or default_model
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{quote(model, safe='')}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": (
            "You are the Smart Credit Ledger assistant. Answer questions in the user's language. "
            "Keep your replies concise and use plain text. You cannot access the user's account, "
            "books, customer records, or balances, and you cannot take actions in the app. "
            "Never invent account details or claim that you changed anything."
        )}]},
        "contents": [
            {"role": "model" if message.role == "assistant" else "user", "parts": [{"text": message.text}]}
            for message in data.messages
        ],
        "generationConfig": {"maxOutputTokens": 2048},
    }

    try:
        async with httpx2.AsyncClient(timeout=30.0) as client:
            result = await client.post(endpoint, headers={"x-goog-api-key": api_key}, json=payload)
            result.raise_for_status()
    except httpx2.HTTPStatusError as error:
        status = error.response.status_code
        logger.warning("Gemini returned HTTP %s", status)
        if status == 429:
            raise HTTPException(429, "AI chat is at its request limit. Try again shortly.") from None
        raise HTTPException(502, "AI chat is temporarily unavailable. Try again shortly.") from None
    except httpx2.TimeoutException:
        raise HTTPException(504, "AI chat took too long to respond. Try again.") from None
    except httpx2.RequestError:
        raise HTTPException(502, "AI chat is temporarily unavailable. Try again shortly.") from None

    try:
        candidates = result.json().get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        reply = "".join(part.get("text", "") for part in parts if not part.get("thought")).strip()
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(502, "AI chat returned an invalid response. Try again.") from None
    if not reply:
        raise HTTPException(422, "Gemini did not return a reply. Try rephrasing your message.")

    response.headers["Cache-Control"] = "no-store"
    return ChatReply(reply=reply)
