"""Local-only development identity dependency."""

from fastapi import HTTPException

from app.core.config import load_settings
from app.core.exceptions import ConfigurationError
from app.core.permissions import UserContext


def development_user() -> UserContext:
    try:
        settings = load_settings()
    except ConfigurationError:
        raise HTTPException(
            status_code=503, detail="Application configuration unavailable"
        ) from None
    if settings.app_env != "development":
        raise HTTPException(status_code=403, detail="Development identity unavailable")
    return UserContext(user_id="local-user", tenant_id="local-tenant")
