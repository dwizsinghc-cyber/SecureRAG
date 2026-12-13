import asyncio
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.api import auth, documents, questions
from app.api.dependencies import authenticated_user
from app.api.request_size import (
    SMALL_BODY_LIMIT,
    UPLOAD_BODY_LIMIT,
    RequestSizeMiddleware,
)
from app.core.permissions import UserContext
from app.main import app


def run_asgi(messages, headers=(), path="/questions"):
    sent = []
    calls = []
    queued = iter(messages)

    async def receive():
        calls.append("receive")
        return next(queued)

    async def send(message):
        sent.append(message)

    async def downstream(scope, read, write):
        received = b""
        while True:
            part = await read()
            received += part.get("body", b"")
            if not part.get("more_body", False):
                break
        calls.append(("downstream", received))
        await write({"type": "http.response.start", "status": 200, "headers": []})
        await write({"type": "http.response.body", "body": b"ok"})

    scope = {"type": "http", "path": path, "headers": list(headers)}
    asyncio.run(RequestSizeMiddleware(downstream)(scope, receive, send))
    return sent, calls


def test_streamed_boundary_and_crossing_limit():
    messages = [
        {
            "type": "http.request",
            "body": b"a" * (SMALL_BODY_LIMIT - 1),
            "more_body": True,
        },
        {"type": "http.request", "body": b"b", "more_body": False},
    ]
    sent, calls = run_asgi(messages)
    assert sent[0]["status"] == 200
    assert calls[-1] == ("downstream", b"a" * (SMALL_BODY_LIMIT - 1) + b"b")
    messages[-1]["body"] = b"bb"
    sent, calls = run_asgi(messages)
    assert sent[0]["status"] == 413
    assert len(sent) == 2
    assert not any(isinstance(call, tuple) for call in calls)


@pytest.mark.parametrize(
    "headers",
    [
        [(b"content-length", b"-1")],
        [(b"content-length", b"abc")],
        [(b"content-length", b"1, 2")],
        [(b"content-length", b"1"), (b"content-length", b"2")],
    ],
)
def test_invalid_or_conflicting_length(headers):
    sent, calls = run_asgi([], headers)
    assert sent[0]["status"] == 400
    assert calls == []


def test_declared_length_and_disconnect():
    sent, calls = run_asgi(
        [], [(b"content-length", str(SMALL_BODY_LIMIT + 1).encode())]
    )
    assert sent[0]["status"] == 413
    assert calls == []
    sent, calls = run_asgi([{"type": "http.disconnect"}])
    assert sent == []
    assert calls == ["receive"]
    sent, _ = run_asgi(
        [{"type": "http.request", "body": b"abc"}], [(b"content-length", b"4")]
    )
    assert sent[0]["status"] == 400


def test_large_upload_spools_and_replays():
    data = b"x" * (UPLOAD_BODY_LIMIT - 1)
    sent, calls = run_asgi([{"type": "http.request", "body": data}], path="/documents")
    assert sent[0]["status"] == 200
    assert calls[-1] == ("downstream", data)
    sent, calls = run_asgi(
        [
            {"type": "http.request", "body": data, "more_body": True},
            {"type": "http.request", "body": b"xx"},
        ],
        path="/documents",
    )
    assert sent[0]["status"] == 413
    assert not any(isinstance(call, tuple) for call in calls)


def test_oversized_endpoints_do_not_reach_business_logic(monkeypatch):
    verify = Mock()
    ingest = Mock()
    answer = Mock()
    monkeypatch.setattr(auth, "verify_password", verify)
    monkeypatch.setattr(documents, "ingest_document", ingest)
    monkeypatch.setattr(questions, "answer_question", answer)
    with TestClient(app) as client:
        for path in ("/auth/login", "/questions"):
            response = client.post(path, content=b"x" * (SMALL_BODY_LIMIT + 1))
            assert response.status_code == 413
        response = client.post("/documents", content=b"x" * (UPLOAD_BODY_LIMIT + 1))
        assert response.status_code == 413
    verify.assert_not_called()
    ingest.assert_not_called()
    answer.assert_not_called()


def test_multipart_upload_checked_before_ingestion(monkeypatch):
    app.dependency_overrides[authenticated_user] = lambda: UserContext(
        "reader", "tenant"
    )
    ingest = Mock(side_effect=AssertionError("must reject before ingestion"))
    monkeypatch.setattr(documents, "ingest_document", ingest)
    try:
        with TestClient(app) as client:
            response = client.post(
                "/documents", files={"file": ("x.txt", b"x" * UPLOAD_BODY_LIMIT)}
            )
        assert response.status_code == 413
        ingest.assert_not_called()
    finally:
        app.dependency_overrides.pop(authenticated_user, None)
