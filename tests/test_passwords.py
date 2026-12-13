import pytest

from app.auth.models import UserAccount
from app.auth.passwords import MAX_PASSWORD_BYTES, hash_password, verify_password


def test_hash_verify_salt_and_hidden_representation():
    first = hash_password("synthetic password")
    second = hash_password("synthetic password")
    assert first.startswith("$argon2id$")
    assert first != second
    assert verify_password("synthetic password", first)
    assert not verify_password("wrong password", first)
    assert first not in repr(UserAccount("tenant", "user", first))


@pytest.mark.parametrize(
    "password", ["", "a" * (MAX_PASSWORD_BYTES + 1), "é" * 513, "\ud800"]
)
def test_password_bounds(password):
    with pytest.raises(ValueError):
        hash_password(password)
    assert not verify_password(password, "invalid")


def test_malformed_hash_and_maximum_password():
    password = "a" * MAX_PASSWORD_BYTES
    encoded = hash_password(password)
    assert verify_password(password, encoded)
    for bad_hash in ("invalid", "$argon2id$v=19$m=broken", ""):
        assert not verify_password(password, bad_hash)
