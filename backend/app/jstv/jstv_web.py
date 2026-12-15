import os
import asyncio
import logging
import httpx
import base64
from datetime import datetime, timedelta

from pydantic import BaseModel, Field, computed_field

from app.utils.datetime import utcnow

from .jstv_error import JSTVAPIRequestError

logger = logging.getLogger(__name__)

semaphore = asyncio.Semaphore(10)  # Limit concurrent web requests


# ==============================================================================
# Config

CLIENT_ID = os.getenv("JOYSTICKTV_CLIENT_ID")
CLIENT_SECRET = os.getenv("JOYSTICKTV_CLIENT_SECRET")
assert CLIENT_ID, "Missing environment variable: JOYSTICKTV_CLIENT_ID"
assert CLIENT_SECRET, "Missing environment variable: JOYSTICKTV_CLIENT_SECRET"

HOST="https://joystick.tv"
API_HOST="https://api.joystick.tv"
WS_HOST="wss://api.joystick.tv/cable"

ACCESS_TOKEN = base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode("ascii")).decode()
GATEWAY_IDENTIFIER = '{"channel":"GatewayChannel"}'

TOKEN_URL = f"{API_HOST}/api/oauth/token"

WEB_TIMEOUT = 10


# ==============================================================================
# Schemas

class AccessData(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: timedelta
    scope: str | None = None

    created_at: datetime = Field(default_factory=utcnow)  # Custom field to calculate `expires_at`

    @computed_field
    @property
    def expires_at(self) -> datetime:
        return self.created_at + self.expires_in

class StreamIdentity(BaseModel):
    channel_id: str
    username: str
    nickname: str | None
    photo_url: str | None
    live: bool


# ==============================================================================
# Functions

async def fetch_init_access_token(auth_code: str) -> AccessData:
    params = {
        "redirect_uri": "unused",
        "code": auth_code,
        "grant_type": "authorization_code",
    }

    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
        "Authorization": f"Basic {ACCESS_TOKEN}",
    }

    try:
        async with semaphore, httpx.AsyncClient(timeout=WEB_TIMEOUT) as client:
            response = await client.post(TOKEN_URL, data=params, headers=headers)
            response.raise_for_status()
            return AccessData.model_validate(response.json())
    except httpx.HTTPStatusError as e:
        logger.error("HTTP error while getting access token: %s", e.response.text)
        raise JSTVAPIRequestError("HTTP error while getting access token") from e
    except httpx.RequestError as e:
        logger.error("Network error while getting access token: %s", e)
        raise JSTVAPIRequestError("Network error while getting access token") from e

async def fetch_refresh_access_token(refresh_token: str) -> AccessData:
    params = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }

    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
        "Authorization": f"Basic {ACCESS_TOKEN}",
    }

    try:
        async with semaphore, httpx.AsyncClient(timeout=WEB_TIMEOUT) as client:
            response = await client.post(TOKEN_URL, data=params, headers=headers)
            response.raise_for_status()
            return AccessData.model_validate(response.json())
    except httpx.HTTPStatusError as e:
        logger.error("HTTP error while refreshing access token: %s", e.response.text)
        raise JSTVAPIRequestError("HTTP error while refreshing access token") from e
    except httpx.RequestError as e:
        logger.error("Network error while refreshing access token: %s", e)
        raise JSTVAPIRequestError("Network error while refreshing access token") from e

async def fetch_identity(access_token: str) -> StreamIdentity:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {access_token}",
    }

    url = f"{API_HOST}/api/v1/me/identity"

    try:
        async with semaphore, httpx.AsyncClient(timeout=WEB_TIMEOUT) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            return StreamIdentity.model_validate(response.json())
    except httpx.HTTPStatusError as e:
        logger.error("HTTP error while fetching stream identity: %s", e.response.text)
        raise JSTVAPIRequestError("HTTP error while fetching stream identity") from e
    except httpx.RequestError as e:
        logger.error("Network error while fetching stream identity: %s", e)
        raise JSTVAPIRequestError("Network error while fetching stream identity") from e

async def send_test_event(event: str, data: str) -> None:
    payload = {
        "sample": {
            "event": event,
            "data": data,
        },
    }

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": f"Basic {ACCESS_TOKEN}",
    }

    url = f"{API_HOST}/echo"

    try:
        async with semaphore, httpx.AsyncClient(timeout=WEB_TIMEOUT) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
    except httpx.HTTPStatusError as e:
        logger.error("HTTP error while sending test event: %s", e.response.text)
        raise JSTVAPIRequestError("HTTP error while sending test event") from e
    except httpx.RequestError as e:
        logger.error("Network error while sending test event: %s", e)
        raise JSTVAPIRequestError("Network error while sending test event") from e
