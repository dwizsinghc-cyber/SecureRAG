"""Bearer authentication against currently active stored accounts."""

from typing import Annotated

import psycopg
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.tokens import verify_access_token
from app.core.config import load_settings
from app.core.exceptions import AuthenticationError, ConfigurationError
from app.core.permissions import UserContext
from app.db.connection import connect_database
from app.db.user_repository import get_user_by_id

bearer_scheme = HTTPBearer(auto_error=False)


def authenticated_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> UserContext:
    """Verify the token and load a matching active account on every request."""
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        settings = load_settings()
        claims = verify_access_token(credentials.credentials, settings)
        with connect_database(settings) as connection:
            user = get_user_by_id(connection, claims.tenant_id, claims.user_id)
        if (
            user is None
            or not user.is_active
            or user.user_id != claims.user_id
            or user.tenant_id != claims.tenant_id
        ):
            raise AuthenticationError("Invalid account")
        return UserContext(user_id=user.user_id, tenant_id=user.tenant_id)
    except (AuthenticationError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except (ConfigurationError, psycopg.Error):
        raise HTTPException(
            status_code=503, detail="Authentication service unavailable"
        ) from None
