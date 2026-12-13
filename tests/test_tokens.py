from dataclasses import replace
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.auth.tokens import create_access_token, verify_access_token
from app.core.config import load_settings
from app.core.exceptions import AuthenticationError, ConfigurationError


@pytest.fixture
def settings():
    return replace(load_settings(), jwt_secret_key="synthetic-test-key-" * 3)


def test_round_trip_and_secret_repr(settings):
    token = create_access_token("alice", "tenant", settings)
    claims = verify_access_token(token, settings)
    assert (claims.user_id, claims.tenant_id) == ("alice", "tenant")
    assert claims.expires_at - claims.issued_at == 30 * 60
    assert settings.jwt_secret_key not in repr(settings)


def test_expiration_and_future_iat(settings):
    now = datetime.now(UTC)
    claims = {
        "sub": "alice",
        "tenant_id": "tenant",
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": now - timedelta(hours=2),
        "exp": now - timedelta(hours=1),
    }
    with pytest.raises(AuthenticationError):
        verify_access_token(
            jwt.encode(claims, settings.jwt_secret_key, algorithm="HS256"), settings
        )
    claims["iat"] = now + timedelta(hours=1)
    claims["exp"] = now + timedelta(hours=2)
    with pytest.raises(AuthenticationError):
        verify_access_token(
            jwt.encode(claims, settings.jwt_secret_key, algorithm="HS256"), settings
        )


def test_tampering_wrong_key_issuer_audience_and_algorithms(settings):
    token = create_access_token("alice", "tenant", settings)
    header, payload, signature = token.split(".")
    altered = f"{header}.{payload}.{'A' if signature[0] != 'A' else 'B'}{signature[1:]}"
    for candidate, config in [
        (altered, settings),
        (
            token,
            replace(settings, jwt_secret_key="another-synthetic-test-secret-123456789"),
        ),
        (token, replace(settings, jwt_issuer="wrong")),
        (token, replace(settings, jwt_audience="wrong")),
        ("invalid", settings),
        ("x" * 8193, settings),
    ]:
        with pytest.raises(AuthenticationError, match="Invalid access token"):
            verify_access_token(candidate, config)
    claims = jwt.decode(token, options={"verify_signature": False})
    for algorithm, key in [("HS384", settings.jwt_secret_key), ("none", None)]:
        with pytest.raises(AuthenticationError):
            verify_access_token(jwt.encode(claims, key, algorithm=algorithm), settings)


def test_required_and_invalid_claims(settings):
    token = create_access_token("alice", "tenant", settings)
    claims = jwt.decode(token, options={"verify_signature": False})
    for key in ("sub", "tenant_id", "iat", "exp", "iss", "aud"):
        incomplete = claims.copy()
        del incomplete[key]
        with pytest.raises(AuthenticationError):
            verify_access_token(
                jwt.encode(incomplete, settings.jwt_secret_key, algorithm="HS256"),
                settings,
            )
    for key, value in [
        ("sub", 12),
        ("tenant_id", []),
        ("sub", " alice "),
        ("iat", True),
        ("exp", "not-a-time"),
    ]:
        invalid = claims | {key: value}
        with pytest.raises(AuthenticationError):
            verify_access_token(
                jwt.encode(invalid, settings.jwt_secret_key, algorithm="HS256"),
                settings,
            )


@pytest.mark.parametrize(
    "changes",
    [
        {"jwt_secret_key": None},
        {"jwt_secret_key": "short"},
        {"jwt_secret_key": "\ud800" * 32},
        {"jwt_access_token_expire_minutes": "0"},
        {"jwt_access_token_expire_minutes": "invalid"},
        {"jwt_issuer": ""},
        {"jwt_audience": " "},
    ],
)
def test_invalid_config_fails_closed(settings, changes):
    invalid = replace(settings, **changes)
    with pytest.raises(ConfigurationError, match="Invalid JWT configuration"):
        create_access_token("alice", "tenant", invalid)
    with pytest.raises(ConfigurationError, match="Invalid JWT configuration"):
        verify_access_token("token", invalid)


def test_non_auth_settings_load_without_jwt_secret(monkeypatch):
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.setenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "invalid")
    settings = load_settings()
    assert settings.jwt_secret_key is None
    with pytest.raises(ConfigurationError):
        create_access_token("alice", "tenant", settings)
