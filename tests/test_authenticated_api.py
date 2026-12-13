from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import jwt
import psycopg
import pytest
from fastapi.testclient import TestClient

from app.api import dependencies, documents, questions
from app.auth.models import UserAccount
from app.auth.tokens import create_access_token
from app.core.config import load_settings
from app.generation.models import Answer
from app.main import app


@pytest.fixture
def auth_setup(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "synthetic-signing-secret-" * 3)
    monkeypatch.setenv("APP_ENV", "production")
    settings = load_settings()
    account = UserAccount("tenant", "alice", "unused", user_id="stored-id")
    state = {"user": account, "closed": 0}

    @contextmanager
    def connect(_settings):
        try:
            yield object()
        finally:
            state["closed"] += 1

    monkeypatch.setattr(dependencies, "connect_database", connect)
    monkeypatch.setattr(
        dependencies,
        "get_user_by_id",
        lambda connection, tenant, user_id: state["user"],
    )
    pipeline = Mock(return_value=Answer("answer", [], True))
    monkeypatch.setattr(questions, "answer_question", pipeline)
    monkeypatch.setattr(
        questions, "EmbeddingService", lambda settings: connect(settings)
    )
    monkeypatch.setattr(
        questions, "GenerationService", lambda settings: connect(settings)
    )
    monkeypatch.setattr(questions, "connect_database", connect)
    upload = Mock(side_effect=AssertionError("Ingestion must not run"))
    monkeypatch.setattr(documents, "ingest_document", upload)
    token = create_access_token(account.user_id, account.tenant_id, settings)
    with TestClient(app) as client:
        yield client, state, pipeline, upload, token, settings


def test_missing_invalid_expired_and_tampered_tokens_deny_before_processing(auth_setup):
    client, state, pipeline, upload, token, settings = auth_setup
    now = datetime.now(UTC)
    expired = jwt.encode(
        {
            "sub": "stored-id",
            "tenant_id": "tenant",
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        },
        settings.jwt_secret_key,
        algorithm="HS256",
    )
    head, body, signature = token.split(".")
    tampered = f"{head}.{body}.{'A' if signature[0] != 'A' else 'B'}{signature[1:]}"
    for header in (
        None,
        "Basic xyz",
        "Bearer invalid",
        f"Bearer {expired}",
        f"Bearer {tampered}",
    ):
        headers = {"Authorization": header} if header else {}
        for path, kwargs in (
            ("/questions", {"json": {"question": "test"}}),
            ("/documents", {"files": {"file": ("x.txt", b"test")}}),
        ):
            response = client.post(path, headers=headers, **kwargs)
            assert response.status_code == 401
            assert response.headers["www-authenticate"] == "Bearer"
            assert response.json() == {"detail": "Not authenticated"}
    pipeline.assert_not_called()
    upload.assert_not_called()
    assert state["closed"] == 0


def test_account_status_and_identity_mismatch(auth_setup):
    client, state, pipeline, _, token, _ = auth_setup
    original = state["user"]
    for account in (
        None,
        replace(original, is_active=False),
        replace(original, tenant_id="other"),
        replace(original, user_id="other"),
    ):
        state["user"] = account
        response = client.post(
            "/questions",
            headers={"Authorization": f"Bearer {token}"},
            json={"question": "test"},
        )
        assert response.status_code == 401
    assert state["closed"] == 4
    pipeline.assert_not_called()


def test_active_account_propagates_identity_and_openapi_security(auth_setup):
    client, state, pipeline, _, token, _ = auth_setup
    response = client.post(
        "/questions",
        headers={"Authorization": f"Bearer {token}"},
        json={"question": "test"},
    )
    assert response.status_code == 200
    user = pipeline.call_args.args[1]
    assert (user.user_id, user.tenant_id, user.roles) == (
        "stored-id",
        "tenant",
        frozenset(),
    )
    schema = client.get("/openapi.json").json()
    assert schema["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
    for path in ("/documents", "/questions"):
        assert {"HTTPBearer": []} in schema["paths"][path]["post"]["security"]
    assert "security" not in schema["paths"]["/health"]["get"]
    assert "security" not in schema["paths"]["/auth/login"]["post"]
    assert state["closed"] >= 1


def test_configuration_and_database_failures_are_safe(auth_setup, monkeypatch):
    client, _, pipeline, _, token, _ = auth_setup
    monkeypatch.delenv("JWT_SECRET_KEY")
    headers = {"Authorization": f"Bearer {token}"}
    assert (
        client.post(
            "/questions", headers=headers, json={"question": "test"}
        ).status_code
        == 503
    )
    monkeypatch.setenv("JWT_SECRET_KEY", "synthetic-signing-secret-" * 3)
    monkeypatch.setattr(
        dependencies,
        "connect_database",
        Mock(side_effect=psycopg.OperationalError("private SQL")),
    )
    response = client.post("/questions", headers=headers, json={"question": "test"})
    assert response.status_code == 503
    assert "private SQL" not in response.text
    pipeline.assert_not_called()


def test_authenticated_upload_owns_document(auth_setup, monkeypatch):
    from app.ingestion.pipeline import ingest_document

    client, _, _, _, token, _ = auth_setup
    monkeypatch.setattr(documents, "ingest_document", ingest_document)
    service = Mock()
    service.embed_documents.return_value = [[1.0] + [0.0] * 767]

    @contextmanager
    def resource(*args):
        yield service

    persist = Mock()
    monkeypatch.setattr(documents, "EmbeddingService", resource)
    monkeypatch.setattr(documents, "connect_database", resource)
    monkeypatch.setattr(documents, "persist_document", persist)
    response = client.post(
        "/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("synthetic.txt", b"synthetic text")},
    )
    assert response.status_code == 201
    permissions = persist.call_args.args[1].permissions
    assert (permissions.owner_id, permissions.tenant_id) == ("stored-id", "tenant")
