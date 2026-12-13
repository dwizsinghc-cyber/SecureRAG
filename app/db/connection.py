"""Connect to PostgreSQL and initialize the schema explicitly."""

import asyncio
import sys
from pathlib import Path

import psycopg

from app.core.config import Settings, load_settings
from app.core.exceptions import ConfigurationError


def _connection_parameters(settings: Settings) -> dict:
    if not settings.postgres_password:
        raise ConfigurationError("POSTGRES_PASSWORD is required for database access")
    return {
        "host": settings.postgres_host,
        "port": settings.postgres_port,
        "dbname": settings.postgres_db,
        "user": settings.postgres_user,
        "password": settings.postgres_password,
        "connect_timeout": 5,
    }


def connect_database(settings: Settings | None = None) -> psycopg.Connection:
    """Open a connection using environment settings, without loading .env."""
    settings = settings if settings is not None else load_settings()
    return psycopg.connect(**_connection_parameters(settings))


async def _check_database_async(settings: Settings) -> None:
    async with asyncio.timeout(5):
        async with await psycopg.AsyncConnection.connect(
            **_connection_parameters(settings)
        ) as connection:
            await connection.execute("SELECT 1")


def _check_database_windows(settings: Settings) -> None:
    # Psycopg requires a selector event loop on Windows.
    asyncio.run(_check_database_async(settings), loop_factory=asyncio.SelectorEventLoop)


async def check_database(settings: Settings) -> None:
    """Check connectivity with a five-second overall deadline."""
    if sys.platform == "win32":
        async with asyncio.timeout(5):
            await asyncio.to_thread(_check_database_windows, settings)
    else:
        await _check_database_async(settings)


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
