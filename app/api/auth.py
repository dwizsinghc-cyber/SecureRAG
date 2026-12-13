"""Local login endpoint for existing accounts."""

from functools import lru_cache

import psycopg
from fastapi import APIRouter, HTTPException, Response

from app.api.schemas import LoginRequest, LoginResponse
from app.auth.passwords import hash_password, verify_password
from app.auth.tokens import _token_configuration, create_access_token
from app.core.config import load_settings
from app.core.exceptions import ConfigurationError
from app.db.connection import connect_database
from app.db.user_repository import get_user_by_username

router = APIRouter()


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return hash_password("synthetic-dummy-value-for-missing-account")


@router.post("/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest, response: Response) -> LoginResponse:
    try:
        settings = load_settings()
        _token_configuration(settings)
        with connect_database(settings) as connection:
            user = get_user_by_username(connection, payload.tenant_id, payload.username)
        password_ok = verify_password(
            payload.password.get_secret_value(),
            user.password_hash if user else _dummy_hash(),
        )
        if user is None or not password_ok or not user.is_active:
            raise HTTPException(
                status_code=401,
                detail="Invalid credentials",
                headers={"Cache-Control": "no-store"},
            )
        token = create_access_token(user.user_id, user.tenant_id, settings)
        response.headers["Cache-Control"] = "no-store"
        return LoginResponse(access_token=token)
    except ConfigurationError:
        raise HTTPException(
            status_code=503,
            detail="Authentication service unavailable",
            headers={"Cache-Control": "no-store"},
        ) from None
    except psycopg.Error:
        raise HTTPException(
            status_code=503,
            detail="Authentication service unavailable",
            headers={"Cache-Control": "no-store"},
        ) from None
