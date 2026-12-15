class JSTVError(Exception):
    """Base exception for all JSTV-related errors."""

class JSTVAuthError(JSTVError):
    """Authentication or token-related failure."""

class JSTVTokenNotFound(JSTVAuthError):
    """No access token exists for the requested channel."""

class JSTVTokenRefreshError(JSTVAuthError):
    """Failed to refresh an access token."""

class JSTVOAuthInitError(JSTVAuthError):
    """OAuth initialization failed."""

class JSTVAPIError(JSTVError):
    """Base exception for JSTV-API exluding authentification."""

class JSTVAPIRequestError(JSTVAPIError):
    """JSTV API request failed."""
