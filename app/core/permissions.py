"""Standalone read decisions over trusted, immutable authorization data.

These models do not authenticate users or enforce access across the application.
"""

from dataclasses import dataclass, field


def _valid_identifier(value: object) -> bool:
    """Accept nonempty, case-sensitive strings without surrounding whitespace."""
    return isinstance(value, str) and bool(value) and value == value.strip()


def _validate_identifier(value: object, name: str) -> None:
    if not _valid_identifier(value):
        raise ValueError(
            f"{name} must be a nonempty string without surrounding whitespace"
        )


def _validate_grants(value: object, name: str) -> None:
    if not isinstance(value, frozenset):
        raise ValueError(f"{name} must be a frozenset")  # noqa: TRY004
    for item in value:
        _validate_identifier(item, name)


@dataclass(frozen=True)
class UserContext:
    """Trusted identity and tenant-scoped roles; does not authenticate a user."""

    user_id: str
    tenant_id: str
    roles: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        _validate_identifier(self.user_id, "user_id")
        _validate_identifier(self.tenant_id, "tenant_id")
        _validate_grants(self.roles, "roles")


@dataclass(frozen=True)
class DocumentPermissions:
    """Trusted read policy for one document, separate from its content."""

    document_id: str
    tenant_id: str
    owner_id: str
    allowed_user_ids: frozenset[str] = field(default_factory=frozenset)
    allowed_roles: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        _validate_identifier(self.document_id, "document_id")
        _validate_identifier(self.tenant_id, "tenant_id")
        _validate_identifier(self.owner_id, "owner_id")
        _validate_grants(self.allowed_user_ids, "allowed_user_ids")
        _validate_grants(self.allowed_roles, "allowed_roles")


def can_read_document(
    user: UserContext | None,
    document_id: str,
    permissions: DocumentPermissions | None,
) -> bool:
    """Evaluate a trusted policy with default-deny and mandatory tenant isolation."""
    if not isinstance(user, UserContext) or not isinstance(
        permissions, DocumentPermissions
    ):
        return False
    if not _valid_identifier(document_id):
        return False
    if permissions.document_id != document_id:
        return False
    if user.tenant_id != permissions.tenant_id:
        return False
    if user.user_id == permissions.owner_id:
        return True
    if user.user_id in permissions.allowed_user_ids:
        return True
    return not user.roles.isdisjoint(permissions.allowed_roles)
