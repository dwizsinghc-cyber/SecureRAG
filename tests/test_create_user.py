from contextlib import nullcontext
from unittest.mock import Mock

from app.auth.passwords import verify_password
from app.db.user_repository import DuplicateUserError
from scripts import create_user


def test_provision_private_password(monkeypatch, capsys):
    monkeypatch.setattr(
        "sys.argv", ["create_user", "--tenant-id", "tenant", "--username", "alice"]
    )
    monkeypatch.setattr(
        create_user,
        "getpass",
        Mock(side_effect=["synthetic password", "synthetic password"]),
    )
    monkeypatch.setattr(create_user, "connect_database", lambda: nullcontext(object()))
    create = Mock()
    monkeypatch.setattr(create_user, "create_user", create)
    assert create_user.main() == 0
    user = create.call_args.args[1]
    assert (user.tenant_id, user.username) == ("tenant", "alice")
    assert verify_password("synthetic password", user.password_hash)
    assert "synthetic password" not in capsys.readouterr().out


def test_provision_rejects_mismatch_and_duplicate(monkeypatch):
    monkeypatch.setattr(
        "sys.argv", ["create_user", "--tenant-id", "tenant", "--username", "alice"]
    )
    monkeypatch.setattr(
        create_user, "getpass", Mock(side_effect=["first password", "other password"])
    )
    create = Mock()
    monkeypatch.setattr(create_user, "create_user", create)
    assert create_user.main() == 1
    create.assert_not_called()
    monkeypatch.setattr(
        create_user,
        "getpass",
        Mock(side_effect=["synthetic password", "synthetic password"]),
    )
    monkeypatch.setattr(create_user, "connect_database", lambda: nullcontext(object()))
    create.side_effect = DuplicateUserError()
    assert create_user.main() == 1
