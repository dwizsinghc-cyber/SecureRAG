"""Create and verify signed access tokens from trusted identities."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import Settings, load_settings
from app.core.exceptions import AuthenticationError, ConfigurationError
from app.core.permissions import UserContext

MAX_TOKEN_LENGTH = 8192


@dataclass(frozen=True)
class VerifiedClaims:
    user_id: str
    tenant_id: str
    issued_at: int
    expires_at: int


def _token_configuration(settings: Settings) -> tuple[bytes, int]:
    try:
        key = settings.jwt_secret_key
        if not isinstance(key, str):
            raise TypeError
        key_bytes = key.encode("utf-8")
        minutes = int(settings.jwt_access_token_expire_minutes)
        if (
            len(key_bytes) < 32
            or not 1 <= minutes <= 525600
            or not isinstance(settings.jwt_issuer, str)
            or not settings.jwt_issuer.strip()
            or not isinstance(settings.jwt_audience, str)
            or not settings.jwt_audience.strip()
        ):
            raise ValueError
        return key_bytes, minutes
    except (ValueError, TypeError, UnicodeError, OverflowError):
        raise ConfigurationError("Invalid JWT configuration") from None


def create_access_token(
    user_id: str, tenant_id: str, settings: Settings | None = None
) -> str:
    """Sign a short-lived token for a trusted, validated identity."""
    settings = settings if settings is not None else load_settings()
    key, minutes = _token_configuration(settings)
    user = UserContext(user_id=user_id, tenant_id=tenant_id)
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": user.user_id,
            "tenant_id": user.tenant_id,
            "iat": now,
            "exp": now + timedelta(minutes=minutes),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        },
        key,
        algorithm="HS256",
    )


def verify_access_token(token: str, settings: Settings | None = None) -> VerifiedClaims:
    """Verify a token; account existence and active status require a later check."""
    settings = settings if settings is not None else load_settings()
    key, _ = _token_configuration(settings)
    if not isinstance(token, str) or not token or len(token) > MAX_TOKEN_LENGTH:
        raise AuthenticationError("Invalid access token")
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["sub", "tenant_id", "iat", "exp", "iss", "aud"]},
        )
        identity = UserContext(user_id=claims["sub"], tenant_id=claims["tenant_id"])
        if (
            type(claims["iat"]) is not int
            or type(claims["exp"]) is not int
            or claims["exp"] <= claims["iat"]
        ):
            raise ValueError
        return VerifiedClaims(
            identity.user_id, identity.tenant_id, claims["iat"], claims["exp"]
        )
    except (
        jwt.InvalidTokenError,
        ValueError,
        TypeError,
        OverflowError,
        KeyError,
        UnicodeError,
    ):
        raise AuthenticationError("Invalid access token") from None
