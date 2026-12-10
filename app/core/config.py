
import os
from dataclasses import dataclass

from app.core.exceptions import ConfigurationError


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_env: str
    log_level: str


def load_settings() -> Settings:
    app_name = os.getenv("APP_NAME", "SecureRAG")
    app_env = os.getenv("APP_ENV", "development").lower()
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()

    valid_environments = {"development", "testing", "production"}
    valid_log_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}

    if app_env not in valid_environments:
        raise ConfigurationError("Invalid APP_ENV value")

    if log_level not in valid_log_levels:
        raise ConfigurationError("Invalid LOG_LEVEL value")

    return Settings(
        app_name=app_name,
        app_env=app_env,
        log_level=log_level,
    )
