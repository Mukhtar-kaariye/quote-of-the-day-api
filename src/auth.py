"""Simple API key authentication and role-based access control."""

import hmac
import os

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader

# Tells FastAPI (and OpenAPI/Swagger) to look for the "X-API-Key" header.
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def _get_configured_keys() -> tuple[str, str]:
    """Read API keys from environment variables (never hardcoded)."""
    user_key = os.getenv("USER_API_KEY", "").strip()
    admin_key = os.getenv("ADMIN_API_KEY", "").strip()
    return user_key, admin_key


def require_user(api_key: str | None = Security(api_key_header)) -> str:
    """Allow either a valid user key or admin key. Returns the caller's role."""
    user_key, admin_key = _get_configured_keys()
    if not user_key and not admin_key:
        # Fail closed: never allow access if keys were not configured.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication keys are not configured on the server.",
        )

    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API key. Send it in the X-API-Key header.",
        )

    # compare_digest prevents timing attacks when comparing secret strings.
    if admin_key and hmac.compare_digest(api_key, admin_key):
        return "admin"
    if user_key and hmac.compare_digest(api_key, user_key):
        return "user"

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid API key.",
    )


def require_admin(role: str = Depends(require_user)) -> str:
    """Allow only requests authenticated with the admin API key."""
    if role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required for this action.",
        )
    return role
