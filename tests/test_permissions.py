from dataclasses import FrozenInstanceError, replace

import pytest

from app.core.models import Document
from app.core.permissions import DocumentPermissions, UserContext, can_read_document
from app.ingestion.fingerprints import compute_content_hash


def test_valid_models_defaults_and_immutability() -> None:
    user = UserContext("alice", "tenant")
    policy = DocumentPermissions("doc", "tenant", "alice")
    assert user.roles == frozenset()
    assert policy.allowed_user_ids == policy.allowed_roles == frozenset()
    with pytest.raises(FrozenInstanceError):
        user.user_id = "bob"
    with pytest.raises(FrozenInstanceError):
        policy.owner_id = "bob"
    with pytest.raises(AttributeError):
        user.roles.add("admin")


@pytest.mark.parametrize("invalid", [None, "", " ", "\t", " x", "x ", 0, True])
@pytest.mark.parametrize("field_name", ["user_id", "tenant_id"])
def test_invalid_user_identifiers(field_name, invalid) -> None:
    values = {"user_id": "user", "tenant_id": "tenant", field_name: invalid}
    with pytest.raises(ValueError):
        UserContext(**values)


@pytest.mark.parametrize("invalid", [None, "", " ", "\t", " x", "x ", 0, True])
@pytest.mark.parametrize("field_name", ["document_id", "tenant_id", "owner_id"])
def test_invalid_policy_identifiers(field_name, invalid) -> None:
    values = {
        "document_id": "doc",
        "tenant_id": "tenant",
        "owner_id": "owner",
        field_name: invalid,
    }
    with pytest.raises(ValueError):
        DocumentPermissions(**values)


@pytest.mark.parametrize("invalid", [None, set(), [], "role", ("role",)])
@pytest.mark.parametrize("field_name", ["roles", "allowed_roles", "allowed_user_ids"])
def test_rejects_invalid_collection_types(field_name, invalid) -> None:
    with pytest.raises(ValueError):
        if field_name == "roles":
            UserContext("user", "tenant", roles=invalid)
        else:
            DocumentPermissions("doc", "tenant", "owner", **{field_name: invalid})


@pytest.mark.parametrize("invalid", [None, "", " ", " role", "role ", 42])
@pytest.mark.parametrize("field_name", ["roles", "allowed_roles", "allowed_user_ids"])
def test_rejects_invalid_collection_elements(field_name, invalid) -> None:
    with pytest.raises(ValueError):
        if field_name == "roles":
            UserContext("user", "tenant", roles=frozenset({invalid}))
        else:
            DocumentPermissions(
                "doc", "tenant", "owner", **{field_name: frozenset({invalid})}
            )


def test_required_fields_cannot_be_omitted() -> None:
    with pytest.raises(TypeError):
        UserContext()
    with pytest.raises(TypeError):
        DocumentPermissions()


@pytest.mark.parametrize(
    ("user", "policy", "expected"),
    [
        (UserContext("owner", "t"), DocumentPermissions("d", "t", "owner"), True),
        (
            UserContext("reader", "t"),
            DocumentPermissions("d", "t", "owner", frozenset({"reader"})),
            True,
        ),
        (
            UserContext("reader", "t", frozenset({"staff"})),
            DocumentPermissions("d", "t", "owner", allowed_roles=frozenset({"staff"})),
            True,
        ),
        (
            UserContext("reader", "t", frozenset({"staff", "other"})),
            DocumentPermissions(
                "d", "t", "owner", allowed_roles=frozenset({"staff", "extra"})
            ),
            True,
        ),
        (UserContext("reader", "t"), DocumentPermissions("d", "t", "owner"), False),
        (
            UserContext("admin", "t", frozenset({"admin"})),
            DocumentPermissions("d", "t", "owner"),
            False,
        ),
        (
            UserContext("Owner", "t", frozenset({"Staff"})),
            DocumentPermissions(
                "d", "t", "owner", frozenset({"owner"}), frozenset({"staff"})
            ),
            False,
        ),
        (UserContext("owner", "other"), DocumentPermissions("d", "t", "owner"), False),
        (
            UserContext("reader", "other"),
            DocumentPermissions("d", "t", "owner", frozenset({"reader"})),
            False,
        ),
        (
            UserContext("reader", "other", frozenset({"staff"})),
            DocumentPermissions("d", "t", "owner", allowed_roles=frozenset({"staff"})),
            False,
        ),
        (UserContext("owner", "T"), DocumentPermissions("d", "t", "owner"), False),
    ],
)
def test_authorization_decisions(user, policy, expected) -> None:
    assert can_read_document(user, "d", policy) is expected


@pytest.mark.parametrize(
    "user,policy",
    [
        (None, None),
        (None, DocumentPermissions("d", "t", "x")),
        (UserContext("x", "t"), None),
        ("x", DocumentPermissions("d", "t", "x")),
        (UserContext("x", "t"), {}),
    ],
)
def test_missing_or_wrong_authorization_inputs_deny(user, policy) -> None:
    assert not can_read_document(user, "d", policy)


@pytest.mark.parametrize("requested", [None, "", " ", " d", "d ", 1, "D", "other"])
def test_invalid_or_mismatched_document_denies(requested) -> None:
    assert not can_read_document(
        UserContext("owner", "t"), requested, DocumentPermissions("d", "t", "owner")
    )


def test_identical_fingerprints_do_not_grant_access() -> None:
    first = Document("one.txt", "same", id="one")
    second = Document("two.txt", "same", id="two")
    assert compute_content_hash(first) == compute_content_hash(second)
    user = UserContext("alice", "t")
    first_policy = DocumentPermissions("one", "t", "alice")
    second_policy = DocumentPermissions("two", "t", "bob")
    assert can_read_document(user, first.id, first_policy)
    assert not can_read_document(user, second.id, second_policy)
    assert not can_read_document(user, second.id, first_policy)


def test_decision_does_not_mutate_inputs() -> None:
    user = UserContext("alice", "t", frozenset({"staff"}))
    policy = DocumentPermissions("d", "t", "bob", allowed_roles=frozenset({"staff"}))
    original_user, original_policy = replace(user), replace(policy)
    assert can_read_document(user, "d", policy)
    assert user == original_user and policy == original_policy
