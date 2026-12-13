from contextlib import contextmanager
from dataclasses import replace
from unittest.mock import Mock

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.api import auth
from app.auth.models import UserAccount
from app.auth.passwords import hash_password
from app.auth.tokens import verify_access_token
from app.core.config import load_settings
from app.main import app


@pytest.fixture
def login_setup(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "synthetic-signing-secret-" * 3)
    account = UserAccount(
        "tenant", "alice", hash_password("synthetic password"), user_id="stored-user"
    )
    state = {"account": account}
    closed = []

    @contextmanager
    def connect(settings):
        try:
            yield object()
        finally:
            closed.append(True)

    def find(connection, tenant, username):
        user = state["account"]
        return (
            user
            if user and (tenant, username) == (user.tenant_id, user.username)
            else None
        )

    monkeypatch.setattr(auth, "connect_database", connect)
    monkeypatch.setattr(auth, "get_user_by_username", find)
    with TestClient(app) as client:
        yield client, state, closed


def test_login_issues_trusted_identity_and_no_store(login_setup):
    client, _, closed = login_setup
    response = client.post(
        "/auth/login",
        json={
            "tenant_id": "tenant",
            "username": "alice",
            "password": "synthetic password",
        },
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["token_type"] == "bearer"
    claims = verify_access_token(response.json()["access_token"], load_settings())
    assert (claims.user_id, claims.tenant_id) == ("stored-user", "tenant")
    assert closed


def test_login_failures_are_indistinguishable(login_setup):
    client, state, _ = login_setup
    requests = [
        {"tenant_id": "tenant", "username": "alice", "password": "wrong"},
        {"tenant_id": "tenant", "username": "missing", "password": "wrong"},
        {"tenant_id": "other", "username": "alice", "password": "wrong"},
    ]
    responses = [client.post("/auth/login", json=body) for body in requests]
    state["account"] = replace(state["account"], is_active=False)
    responses.append(
        client.post(
            "/auth/login",
            json={
                "tenant_id": "tenant",
                "username": "alice",
                "password": "synthetic password",
            },
        )
    )
    assert all(
        response.status_code == 401
        and response.json() == {"detail": "Invalid credentials"}
        for response in responses
    )


def test_login_validation_and_service_failures(login_setup, monkeypatch):
    client, _, _ = login_setup
    response = client.post(
        "/auth/login",
        json={"tenant_id": "tenant", "username": "", "password": "secret-do-not-echo"},
    )
    assert response.status_code == 422
    assert "secret-do-not-echo" not in response.text
    monkeypatch.delenv("JWT_SECRET_KEY")
    request = {
        "tenant_id": "tenant",
        "username": "alice",
        "password": "synthetic password",
    }
    assert client.post("/auth/login", json=request).status_code == 503
    monkeypatch.setenv("JWT_SECRET_KEY", "synthetic-signing-secret-" * 3)
    monkeypatch.setattr(
        auth,
        "connect_database",
        Mock(side_effect=psycopg.OperationalError("private SQL")),
    )
    response = client.post("/auth/login", json=request)
    assert response.status_code == 503
    assert "private SQL" not in response.text
