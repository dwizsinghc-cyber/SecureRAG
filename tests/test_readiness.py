import asyncio
from contextlib import nullcontext
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

from app import main
from app.core.exceptions import ConfigurationError
from app.db import connection


@pytest.fixture
def production_settings(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "synthetic-signing-secret-" * 3)
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-api-key")
    monkeypatch.setenv("POSTGRES_PASSWORD", "synthetic-password")
    monkeypatch.setenv("POSTGRES_HOST", "127.0.0.1")
    monkeypatch.setenv("POSTGRES_PORT", "5433")
    monkeypatch.setenv("POSTGRES_DB", "synthetic")
    monkeypatch.setenv("POSTGRES_USER", "synthetic")


@pytest.mark.parametrize(
    "variable",
    ["JWT_SECRET_KEY", "GEMINI_API_KEY", "POSTGRES_PASSWORD", "POSTGRES_HOST"],
)
def test_production_startup_rejects_missing_configuration(
    production_settings, monkeypatch, variable
):
    monkeypatch.setenv(variable, "")
    application = main.create_app()
    with pytest.raises(ConfigurationError), TestClient(application):
        pass


def test_production_startup_disables_docs_and_does_not_contact_gemini(
    production_settings, monkeypatch
):
    provider = Mock(side_effect=AssertionError("Unexpected Gemini request"))
    monkeypatch.setattr("google.genai.Client", provider)
    application = main.create_app()
    with TestClient(application) as client:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert client.get(path).status_code == 404
        assert client.get("/health").json() == {"status": "ok"}
        assert client.post("/questions", json={"question": "test"}).status_code == 401
    provider.assert_not_called()


def test_production_rejects_invalid_jwt_and_resource_limits(
    production_settings, monkeypatch
):
    monkeypatch.setenv("JWT_SECRET_KEY", "short")
    with pytest.raises(ConfigurationError, match="JWT"), TestClient(main.create_app()):
        pass
    monkeypatch.setenv("JWT_SECRET_KEY", "synthetic-signing-secret-" * 3)
    monkeypatch.setattr("app.core.runtime.UPLOAD_BODY_LIMIT", 1)
    with (
        pytest.raises(ConfigurationError, match="resource limit"),
        TestClient(main.create_app()),
    ):
        pass


def test_development_starts_without_credentials_and_has_docs(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    for variable in ("JWT_SECRET_KEY", "GEMINI_API_KEY", "POSTGRES_PASSWORD"):
        monkeypatch.delenv(variable, raising=False)
    application = main.create_app()
    with TestClient(application) as client:
        assert client.get("/docs").status_code == 200
        assert client.get("/openapi.json").status_code == 200
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 503


def test_readiness_success_and_failure_are_sanitized(production_settings, monkeypatch):
    check = AsyncMock()
    provider = Mock(side_effect=AssertionError("Unexpected Gemini request"))
    monkeypatch.setattr(main, "check_database", check)
    monkeypatch.setattr("google.genai.Client", provider)
    with TestClient(main.create_app()) as client:
        response = client.get("/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready"}
        check.side_effect = RuntimeError("secret connection details")
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "not ready"}
        assert "secret" not in response.text
    assert check.await_count == 2
    provider.assert_not_called()


def test_production_unexpected_errors_do_not_leak_in_response(
    production_settings, monkeypatch
):
    monkeypatch.setattr(
        "app.api.auth.connect_database", lambda settings: nullcontext(object())
    )
    monkeypatch.setattr(
        "app.api.auth.get_user_by_username",
        Mock(side_effect=RuntimeError("private database detail")),
    )
    with TestClient(main.create_app(), raise_server_exceptions=False) as client:
        response = client.post(
            "/auth/login",
            json={"tenant_id": "tenant", "username": "alice", "password": "secret"},
        )
    assert response.status_code == 500
    assert "private" not in response.text
    assert "Traceback" not in response.text


def test_startup_fails_if_environment_changes_after_app_creation(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    application = main.create_app()
    monkeypatch.setenv("APP_ENV", "production")
    with (
        pytest.raises(ConfigurationError, match="APP_ENV changed"),
        TestClient(application),
    ):
        pass


def test_database_check_enforces_overall_timeout(production_settings, monkeypatch):
    async def never_connect(**kwargs):
        await asyncio.Future()

    original_timeout = asyncio.timeout
    monkeypatch.setattr(connection.psycopg.AsyncConnection, "connect", never_connect)
    monkeypatch.setattr(
        connection.asyncio, "timeout", lambda seconds: original_timeout(0.01)
    )
    with pytest.raises(TimeoutError):
        asyncio.run(connection.check_database(main.load_settings()))
