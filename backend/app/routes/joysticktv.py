from typing import ClassVar
import time
import logging
import urllib.parse
import base64
import hashlib
import secrets
import dataclasses

from fastapi import APIRouter, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.exceptions import HTTPException

from app.settings import SERVER_URL
from app.jstv import jstv_web, jstv_auth
from app.jstv.jstv_error import JSTVAuthError

OAUTH_INIT_PATH = "/oauth/install"
OAUTH_CALLBACK_PATH = "/oauth/callback"

OAUTH_STATE_TTL = 60 * 10  # Maximum lifetime of OAuth states in seconds
OAUTH_MAX_STATES = 100  # Maximum number of active OAuth states, for security

# Bot scopes as describes in: https://support.joystick.tv/developer_support/#scopes
BOT_SCOPES_STR = " ".join([
    "identity:read",  # Read the streamer’s profile (username, display name, avatar, ID)
    "stream:read",  # Read public stream state and receive stream events
    "chat:read",  # Receive chat messages
    "chat:write",  # Send chat messages
    # "followers:read",  # List the streamer’s followers (usernames only)
    # "moderators:read",  # List the streamer’s moderators (usernames only)
    # "subscribers:read",  # List the streamer’s subscribers (usernames only)
    "chat:whisper:write",  # Send whispers as the streamer
    # "chat:moderate",  # Delete messages, ban, and time out users
    # "moderators:manage",  # Add and remove the streamer’s moderators
    # "stream:manage",  # Update the streamer’s stream settings
    # "tip_menus:manage",  # View, create, update, and delete the streamer’s tip menus
    # "tip_goals:manage",  # View, create, update, and delete the streamer’s tip goals
    # "tip_wheels:manage",  # View, create, update, and delete the streamer’s casino wheels
])

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/jstv", tags=["jstv"])

# NOTE: This must EXACTLY match the URI set on the bots settings page on joystick.tv.
OAUTH_REDIRECT_URI = f"http://{SERVER_URL}{router.prefix}{OAUTH_CALLBACK_PATH}/"


# ==============================================================================
# Helper functions

def build_oauth_url(state: str, code_challenge: str) -> str:
    return f"{jstv_web.HOST}/api/oauth/authorize?" + urllib.parse.urlencode({
        "response_type": "code",
        "client_id": jstv_web.CLIENT_ID,
        "scope": BOT_SCOPES_STR,
        "redirect_uri": OAUTH_REDIRECT_URI,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "state": state,
    })


# ==============================================================================
# Helper classes

class OAuthPending:
    """Generate and hold data of pending OAuth entries."""

    _entries: ClassVar[dict[str, "Entry"]] = {}

    @classmethod
    def make(cls) -> tuple[str, "Entry"]:
        state = secrets.token_urlsafe(32)
        entry = cls.Entry(
            code_verifier=secrets.token_urlsafe(64),
        )
        return state, entry

    @classmethod
    def set(cls, state: str, entry: "Entry") -> None:
        # Remove oldest entries if the limit is exceeded
        if OAUTH_MAX_STATES > 0:
            while len(cls._entries) >= OAUTH_MAX_STATES:
                oldest = min(
                    cls._entries,
                    key=lambda state: cls._entries[state].created_at
                )
                del cls._entries[oldest]

        # Add entry
        cls._entries[state] = entry

    @classmethod
    def add(cls) -> tuple[str, "Entry"]:
        state, entry = cls.make()
        cls.set(state, entry)
        return state, entry

    @classmethod
    def pop(cls, state: str) -> "Entry | None":
        return cls._entries.pop(state, None)

    @classmethod
    def prune(cls) -> None:
        # Remove expired entires
        expired = [
            state
            for state, entry in cls._entries.items()
            if entry.has_expired()
        ]

        for state in expired:
            del cls._entries[state]

    @dataclasses.dataclass(frozen=True)
    class Entry:
        code_verifier: str

        created_at: float = dataclasses.field(default_factory=time.monotonic)

        @property
        def code_challenge(self) -> str:
            return base64.urlsafe_b64encode(
                hashlib.sha256(self.code_verifier.encode("ascii")).digest()
            ).rstrip(b"=").decode("ascii")

        def has_expired(self) -> bool:
            return time.monotonic() - self.created_at > OAUTH_STATE_TTL


# ==============================================================================
# Endpoints

@router.get(OAUTH_INIT_PATH)
async def install():
    OAuthPending.prune()
    state, entry = OAuthPending.add()

    oauth_url = build_oauth_url(state, entry.code_challenge)

    return RedirectResponse(url=oauth_url)

@router.get(OAUTH_CALLBACK_PATH)
async def callback(state: str, code: str):
    entry = OAuthPending.pop(state)

    if entry is None:
        logging.error("Invalid OAuth state: %s", state)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OAuth state")

    if entry.has_expired():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OAuth state expired")

    try:
        # Get access token
        await jstv_auth.init_access_token(code, entry.code_verifier, OAUTH_REDIRECT_URI)
        return HTMLResponse("Bot started!")

    except JSTVAuthError as e:
        # Something went wrong with HTTP request
        logger.error("HTTP error in callback: %s", e)
        return HTMLResponse(f"Error fetching data from {jstv_web.API_HOST}", status_code=status.HTTP_502_BAD_GATEWAY)
