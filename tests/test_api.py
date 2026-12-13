import os
import subprocess
import sys

from fastapi.testclient import TestClient

from app.main import app


def test_health_and_openapi_without_credentials(monkeypatch):
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        schema = client.get("/openapi.json")
        assert schema.status_code == 200
        assert schema.json()["info"]["title"] == "SecureRAG"
        assert "/health" in schema.json()["paths"]
        assert client.get("/docs").status_code == 200


def test_import_without_external_service_connections():
    code = """
import socket
from unittest.mock import patch
with patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected connection')):
    import app.main
"""
    environment = os.environ.copy()
    environment.pop("POSTGRES_PASSWORD", None)
    environment.pop("GEMINI_API_KEY", None)
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
        env=environment,
    )
    assert result.returncode == 0, result.stderr
