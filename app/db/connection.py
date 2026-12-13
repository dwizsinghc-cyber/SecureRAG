"""Connect to PostgreSQL and initialize the schema explicitly."""

from pathlib import Path

import psycopg

from app.core.config import Settings, load_settings
from app.core.exceptions import ConfigurationError


def connect_database(settings: Settings | None = None) -> psycopg.Connection:
    """Open a connection using environment settings, without loading .env."""
    settings = settings if settings is not None else load_settings()
    if not settings.postgres_password:
        raise ConfigurationError("POSTGRES_PASSWORD is required for database access")
    return psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_db,
        user=settings.postgres_user,
        password=settings.postgres_password,
        connect_timeout=5,
    )


def initialize_schema(connection: psycopg.Connection) -> None:
    """Create missing tables and indexes without altering existing tables."""
    sql = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with connection.transaction():
        connection.execute(sql)


def main() -> None:
    with connect_database() as connection:
        initialize_schema(connection)
    print("Schema initialization completed.")


if __name__ == "__main__":
    main()
