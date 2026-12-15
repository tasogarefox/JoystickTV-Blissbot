import time
import logging
import secrets
from dataclasses import dataclass

from fastapi import APIRouter, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.exceptions import HTTPException

from app.jstv import jstv_web, jstv_auth
from app.jstv.jstv_error import JSTVAuthError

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

pending_oauth: dict[str, "PendingOAuthEntry"] = {}


# ==============================================================================
# Helper functions

def build_oauth_url(state: str) -> str:
    return f"{jstv_web.HOST}/api/oauth/authorize?" + "&".join([
        f"client_id={jstv_web.CLIENT_ID}",
        f"scope={BOT_SCOPES_STR}",
        f"state={state}",
    ])

def cleanup_expired_oauth_states():
    now = time.time()

    # Remove expired entires
    expired = [
        state
        for state, data in pending_oauth.items()
        if now - data.created_at > OAUTH_STATE_TTL
    ]

    for state in expired:
        del pending_oauth[state]

    # Remove oldest entries if the limit is exceeded
    while len(pending_oauth) > OAUTH_MAX_STATES:
        oldest = min(
            pending_oauth,
            key=lambda state: pending_oauth[state].created_at
        )
        del pending_oauth[oldest]


# ==============================================================================
# Helper classes

@dataclass(frozen=True)
class PendingOAuthEntry:
    created_at: float


# ==============================================================================
# Endpoints

@router.get("/oauth/install")
async def install():
    cleanup_expired_oauth_states()

    state = secrets.token_urlsafe(32)

    pending_oauth[state] = PendingOAuthEntry(
        created_at=time.time(),
    )

    oauth_url = build_oauth_url(state)

    # logger.info("OAuth request with state: %s", state)
    return RedirectResponse(url=oauth_url)

@router.get("/oauth/callback")
async def callback(state: str, code: str):
    request_data = pending_oauth.pop(state, None)

    if request_data is None:
        logging.error("Invalid OAuth state: %s", state)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OAuth state")

    if time.time() - request_data.created_at > OAUTH_STATE_TTL:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OAuth state expired")

    try:
        # Get access token
        await jstv_auth.init_access_token(code)
        return HTMLResponse("Bot started!")

    except JSTVAuthError as e:
        # Something went wrong with HTTP request
        logger.error("HTTP error in callback: %s", e)
        return HTMLResponse(f"Error fetching data from {jstv_web.API_HOST}", status_code=status.HTTP_502_BAD_GATEWAY)
