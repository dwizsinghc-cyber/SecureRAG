"""Tenant-scoped user account persistence."""

import psycopg
from argon2 import extract_parameters
from argon2.exceptions import InvalidHashError
from psycopg.pq import TransactionStatus
from psycopg.rows import class_row

from app.auth.models import UserAccount


class DuplicateUserError(ValueError):
    """The account identifier or tenant username is already in use."""


def create_user(connection: psycopg.Connection, user: UserAccount) -> UserAccount:
    """Insert a user and return its database-generated creation timestamp."""
    if connection.info.transaction_status != TransactionStatus.IDLE:
        raise ValueError("Database connection must be idle before user creation")
    if any(
        not isinstance(value, str) or not value or value != value.strip()
        for value in (user.user_id, user.tenant_id, user.username)
    ):
        raise ValueError("User identifiers must be nonempty and trimmed")
    try:
        if not isinstance(user.password_hash, str) or not user.password_hash.startswith(
            "$argon2id$"
        ):
            raise ValueError
        extract_parameters(user.password_hash)
    except (InvalidHashError, ValueError):
        raise ValueError("An encoded Argon2id password hash is required") from None
    try:
        with (
            connection.transaction(),
            connection.cursor(row_factory=class_row(UserAccount)) as cursor,
        ):
            cursor.execute(
                """INSERT INTO users (user_id, tenant_id, username, password_hash, is_active)
                   VALUES (%s, %s, %s, %s, %s)
                   RETURNING user_id, tenant_id, username, password_hash, is_active, created_at""",
                (
                    user.user_id,
                    user.tenant_id,
                    user.username,
                    user.password_hash,
                    user.is_active,
                ),
            )
            return cursor.fetchone()
    except psycopg.errors.UniqueViolation:
        raise DuplicateUserError("User account already exists") from None


def get_user_by_username(
    connection: psycopg.Connection, tenant_id: str, username: str
) -> UserAccount | None:
    """Find a username in its tenant."""
    with connection.cursor(row_factory=class_row(UserAccount)) as cursor:
        cursor.execute(
            "SELECT user_id, tenant_id, username, password_hash, is_active, created_at FROM users WHERE tenant_id = %s AND username = %s",
            (tenant_id, username),
        )
        return cursor.fetchone()


def get_user_by_id(
    connection: psycopg.Connection, tenant_id: str, user_id: str
) -> UserAccount | None:
    """Find an account by ID within a tenant."""
    with connection.cursor(row_factory=class_row(UserAccount)) as cursor:
        cursor.execute(
            "SELECT user_id, tenant_id, username, password_hash, is_active, created_at FROM users WHERE tenant_id = %s AND user_id = %s",
            (tenant_id, user_id),
        )
        return cursor.fetchone()
