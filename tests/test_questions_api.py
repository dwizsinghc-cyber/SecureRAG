from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.api import questions
from app.api.dependencies import authenticated_user
from app.core.exceptions import EmbeddingError
from app.core.permissions import UserContext
from app.generation.models import ABSTENTION, Answer, Citation
from app.main import app


@pytest.fixture
def setup_api(monkeypatch):
    app.dependency_overrides[authenticated_user] = lambda: UserContext(
        "alice", "tenant-a"
    )
    embedding = Mock()
    generator = Mock()
    connection = Mock()
    closed = []

    @contextmanager
    def resource(name, obj):
        try:
            yield obj
        finally:
            closed.append(name)

    monkeypatch.setattr(
        questions, "EmbeddingService", lambda settings: resource("embedding", embedding)
    )
    monkeypatch.setattr(
        questions,
        "GenerationService",
        lambda settings: resource("generator", generator),
    )
    monkeypatch.setattr(
        questions, "connect_database", lambda settings: resource("database", connection)
    )
    pipeline = Mock()
    monkeypatch.setattr(questions, "answer_question", pipeline)
    try:
        with TestClient(app) as client:
            yield client, pipeline, closed
    finally:
        app.dependency_overrides.pop(authenticated_user, None)


def test_cited_answer_and_identity(setup_api):
    client, pipeline, closed = setup_api
    citation = Citation("S1", "chunk", "doc", "handbook.txt", 2)
    pipeline.return_value = Answer("25 days [S1]", [citation], False)
    response = client.post("/questions", json={"question": "How much leave?"})
    assert response.status_code == 200
    assert response.json() == {
        "answer": "25 days [S1]",
        "citations": [
            {
                "source_id": "S1",
                "chunk_id": "chunk",
                "document_id": "doc",
                "filename": "handbook.txt",
                "page_number": 2,
            }
        ],
        "abstained": False,
    }
    user = pipeline.call_args.args[1]
    assert (user.user_id, user.tenant_id, user.roles) == (
        "alice",
        "tenant-a",
        frozenset(),
    )
    assert closed == ["database", "generator", "embedding"]


def test_abstention(setup_api):
    client, pipeline, closed = setup_api
    pipeline.return_value = Answer(ABSTENTION, [], True)
    response = client.post("/questions", json={"question": "Unknown?"})
    assert response.status_code == 200
    assert response.json() == {"answer": ABSTENTION, "citations": [], "abstained": True}
    assert len(closed) == 3


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"question": ""},
        {"question": "  "},
        {"question": 12},
        {"question": "sensitive", "user_id": "other"},
    ],
)
def test_invalid_request_is_safe(setup_api, payload):
    client, pipeline, closed = setup_api
    response = client.post("/questions", json=payload)
    assert response.status_code == 422
    assert "sensitive" not in response.text
    pipeline.assert_not_called()
    assert not closed


def test_configured_question_limit_and_missing_identity(setup_api, monkeypatch):
    client, pipeline, closed = setup_api
    monkeypatch.setenv("MAX_QUESTION_CHARS", "5")
    response = client.post("/questions", json={"question": "secret long question"})
    assert response.status_code == 422
    assert "secret" not in response.text
    app.dependency_overrides.pop(authenticated_user)
    assert client.post("/questions", json={"question": "short"}).status_code == 401
    pipeline.assert_not_called()
    assert not closed


def test_provider_failure_is_safe_and_releases_resources(setup_api):
    client, pipeline, closed = setup_api
    pipeline.side_effect = EmbeddingError("secret provider response")
    response = client.post("/questions", json={"question": "question"})
    assert response.status_code == 502
    assert "secret" not in response.text
    assert closed == ["database", "generator", "embedding"]
