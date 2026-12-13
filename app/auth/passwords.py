"""Password hashing with pwdlib's recommended Argon2 configuration."""

from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError

MAX_PASSWORD_BYTES = 1024
_hasher = PasswordHash.recommended()


def _valid_password(password: str) -> bool:
    if (
        not isinstance(password, str)
        or not password
        or len(password) > MAX_PASSWORD_BYTES
    ):
        return False
    try:
        return len(password.encode("utf-8")) <= MAX_PASSWORD_BYTES
    except UnicodeEncodeError:
        return False


def hash_password(password: str) -> str:
    """Hash a nonempty UTF-8 password of at most 1024 bytes."""
    if not _valid_password(password):
        raise ValueError("Password must be nonempty UTF-8 and at most 1024 bytes")
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Return false for invalid passwords or malformed stored hashes."""
    if not _valid_password(password) or not isinstance(password_hash, str):
        return False
    try:
        return _hasher.verify(password, password_hash)
    except (UnknownHashError, HashVerificationError, UnicodeError, ValueError):
        return False
