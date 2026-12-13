from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.api import documents
from app.api.dependencies import authenticated_user
from app.core.exceptions import EmbeddingError
from app.core.permissions import UserContext
from app.main import app


@pytest.fixture
def client(monkeypatch):
    app.dependency_overrides[authenticated_user] = lambda: UserContext(
        "alice", "tenant-a"
    )
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(authenticated_user, None)


@pytest.fixture
def dependencies(monkeypatch):
    paths = []
    original = documents.ingest_document

    def track_path(path, *args, **kwargs):
        paths.append(Path(path))
        return original(path, *args, **kwargs)

    service = Mock()
    service.embed_documents.return_value = [[1.0] + [0.0] * 767]
    service_context = Mock()
    service_context.__enter__ = Mock(return_value=service)
    service_context.__exit__ = Mock(return_value=False)

    connection = Mock()

    @contextmanager
    def connect():
        try:
            yield connection
        finally:
            connection.close()

    persist = Mock()
    monkeypatch.setattr(documents, "ingest_document", track_path)
    monkeypatch.setattr(documents, "EmbeddingService", lambda: service_context)
    monkeypatch.setattr(documents, "connect_database", connect)
    monkeypatch.setattr(documents, "persist_document", persist)
    return paths, service, service_context, connection, persist


def test_upload_success_and_cleanup(client, dependencies):
    paths, service, service_context, connection, persist = dependencies
    response = client.post(
        "/documents",
        files={"file": ("example.txt", b"synthetic text", "application/pdf")},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["filename"] == "example.txt"
    assert body["chunk_count"] == 1
    snapshot = persist.call_args.args[1]
    assert body["document_id"] == snapshot.document.id
    assert snapshot.document.filename == "example.txt"
    assert (snapshot.permissions.owner_id, snapshot.permissions.tenant_id) == (
        "alice",
        "tenant-a",
    )
    service.embed_documents.assert_called_once()
    service_context.__exit__.assert_called_once()
    connection.close.assert_called_once()
    assert paths and not paths[0].exists()


@pytest.mark.parametrize(
    "filename",
    ["../bad.txt", "C:\\bad.txt", "C:bad.txt", "CON.txt", "bad?.txt", "/tmp/bad.txt"],
)
def test_rejects_unsafe_filenames(client, dependencies, filename):
    body = (
        f'--boundary\r\nContent-Disposition: form-data; name="file"; filename="{filename}"'
        "\r\nContent-Type: text/plain\r\n\r\ncontent\r\n--boundary--\r\n"
    ).encode()
    response = client.post(
        "/documents",
        content=body,
        headers={"Content-Type": "multipart/form-data; boundary=boundary"},
    )
    assert response.status_code == 400
    dependencies[1].embed_documents.assert_not_called()


def test_invalid_and_oversized_uploads(client, dependencies, monkeypatch):
    assert client.post("/documents").status_code == 422
    assert (
        client.post("/documents", files={"file": ("file.csv", b"text")}).status_code
        == 415
    )
    assert (
        client.post("/documents", files={"file": ("file.pdf", b"invalid")}).status_code
        == 400
    )
    monkeypatch.setattr(documents, "MAX_FILE_SIZE", 4)
    assert (
        client.post("/documents", files={"file": ("file.txt", b"12345")}).status_code
        == 413
    )
    dependencies[1].embed_documents.assert_not_called()
    assert all(not path.exists() for path in dependencies[0])


def test_missing_identity_is_rejected(client, dependencies):
    app.dependency_overrides.pop(authenticated_user)
    response = client.post("/documents", files={"file": ("file.txt", b"text")})
    assert response.status_code == 401
    dependencies[1].embed_documents.assert_not_called()


@pytest.mark.parametrize("failure", ["embedding", "database"])
def test_dependency_failure_is_safe_and_cleans_up(client, dependencies, failure):
    paths, service, service_context, connection, persist = dependencies
    if failure == "embedding":
        service.embed_documents.side_effect = EmbeddingError("sensitive text")
    else:
        persist.side_effect = psycopg.OperationalError("sensitive SQL")
    response = client.post("/documents", files={"file": ("file.txt", b"text")})
    assert response.status_code == 503
    assert "sensitive" not in response.text
    assert paths and not paths[0].exists()
    service_context.__exit__.assert_called_once()
    if failure == "database":
        connection.close.assert_called_once()
