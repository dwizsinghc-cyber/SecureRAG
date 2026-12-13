"""Validation shared by production startup and readiness."""

import os

from app.api.rate_limit import LIMITS, MAX_TRACKED_IDENTITIES, WINDOW_SECONDS
from app.api.request_size import SMALL_BODY_LIMIT, UPLOAD_BODY_LIMIT
from app.auth.tokens import _token_configuration
from app.core.config import Settings
from app.core.exceptions import ConfigurationError
from app.ingestion.loaders import MAX_FILE_SIZE


def validate_runtime_configuration(settings: Settings) -> None:
    """Validate local configuration without contacting external services."""
    _token_configuration(settings)
    if (
        not settings.gemini_api_key
        or settings.gemini_api_key != settings.gemini_api_key.strip()
        or any(ord(character) < 32 for character in settings.gemini_api_key)
    ):
        raise ConfigurationError("Invalid GEMINI_API_KEY configuration")
    for value in (settings.postgres_host, settings.postgres_db, settings.postgres_user):
        if (
            not isinstance(value, str)
            or not value
            or value != value.strip()
            or "\x00" in value
        ):
            raise ConfigurationError("Invalid database configuration")
    if settings.app_env == "production" and any(
        not os.getenv(name)
        for name in ("POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB", "POSTGRES_USER")
    ):
        raise ConfigurationError(
            "Explicit production database configuration is required"
        )
    if (
        not settings.postgres_password
        or not settings.postgres_password.strip()
        or "\x00" in settings.postgres_password
    ):
        raise ConfigurationError("Invalid database configuration")
    if not 1 <= settings.postgres_port <= 65535:
        raise ConfigurationError("Invalid database configuration")
    if (
        SMALL_BODY_LIMIT <= 0
        or UPLOAD_BODY_LIMIT < MAX_FILE_SIZE
        or WINDOW_SECONDS <= 0
        or MAX_TRACKED_IDENTITIES <= 0
        or any(value <= 0 for value in LIMITS.values())
    ):
        raise ConfigurationError("Invalid resource limit configuration")
