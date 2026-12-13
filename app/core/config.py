import os
from dataclasses import dataclass, field

from app.core.exceptions import ConfigurationError


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_env: str
    log_level: str
    gemini_api_key: str | None = field(default=None, repr=False)
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    embedding_batch_size: int = 32
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5433
    postgres_db: str = "securerag"
    postgres_user: str = "securerag"
    postgres_password: str | None = field(default=None, repr=False)


def load_settings() -> Settings:
    app_name = os.getenv("APP_NAME", "SecureRAG")
    app_env = os.getenv("APP_ENV", "development").lower()
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    embedding_model = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
    try:
        embedding_dimensions = int(os.getenv("EMBEDDING_DIMENSIONS", "768"))
        embedding_batch_size = int(os.getenv("EMBEDDING_BATCH_SIZE", "32"))
    except ValueError:
        raise ConfigurationError("Invalid embedding configuration") from None

    try:
        postgres_port = int(os.getenv("POSTGRES_PORT", "5433"))
    except ValueError:
        raise ConfigurationError("Invalid POSTGRES_PORT") from None

    if embedding_model != "gemini-embedding-001":
        raise ConfigurationError("Unsupported embedding model")
    if embedding_dimensions != 768:
        raise ConfigurationError("Embedding dimensions must be 768")
    if not 1 <= embedding_batch_size <= 100:
        raise ConfigurationError("Embedding batch size must be between 1 and 100")
    if not 1 <= postgres_port <= 65535:
        raise ConfigurationError("Invalid POSTGRES_PORT")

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
        gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
        embedding_model=embedding_model,
        embedding_dimensions=embedding_dimensions,
        embedding_batch_size=embedding_batch_size,
        postgres_host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        postgres_port=postgres_port,
        postgres_db=os.getenv("POSTGRES_DB", "securerag"),
        postgres_user=os.getenv("POSTGRES_USER", "securerag"),
        postgres_password=os.getenv("POSTGRES_PASSWORD") or None,
    )
