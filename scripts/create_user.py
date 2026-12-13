"""Provision an account from a private local terminal."""

import argparse
import warnings
from getpass import GetPassWarning, getpass

import psycopg

from app.auth.models import UserAccount
from app.auth.passwords import hash_password
from app.core.exceptions import ConfigurationError
from app.db.connection import connect_database
from app.db.user_repository import DuplicateUserError, create_user

MIN_PASSWORD_CHARACTERS = 12


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a local user account")
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--username", required=True)
    args = parser.parse_args()
    for value in (args.tenant_id, args.username):
        if not value or value != value.strip() or len(value) > 128 or "\x00" in value:
            parser.error("Tenant ID and username must be 1 to 128 trimmed characters")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = getpass("Password: ")
            confirmation = getpass("Confirm password: ")
        if password != confirmation:
            print("Passwords do not match.")
            return 1
        if len(password) < MIN_PASSWORD_CHARACTERS:
            print("Password must have at least 12 characters.")
            return 1
        encoded = hash_password(password)
        with connect_database() as connection:
            create_user(connection, UserAccount(args.tenant_id, args.username, encoded))
        print("User account created.")
        return 0
    except DuplicateUserError:
        print("User account already exists.")
    except ValueError:
        print("Invalid password.")
    except (ConfigurationError, psycopg.Error):
        print("Unable to create user account.")
    except (EOFError, KeyboardInterrupt, GetPassWarning):
        print("A private interactive terminal is required.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
