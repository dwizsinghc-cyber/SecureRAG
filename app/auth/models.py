"""Internal user account representation."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4


@dataclass(frozen=True)
class UserAccount:
    tenant_id: str
    username: str
    password_hash: str = field(repr=False)
    user_id: str = field(default_factory=lambda: str(uuid4()))
    is_active: bool = True
    created_at: datetime | None = None
