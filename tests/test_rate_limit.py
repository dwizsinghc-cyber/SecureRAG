from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.api import auth, documents, questions
from app.api.dependencies import authenticated_user
from app.api.rate_limit import SlidingWindowLimiter
from app.core.permissions import UserContext
from app.generation.models import Answer
from app.main import app


def test_sliding_window_and_independent_policies():
    now = [100.0]
    limiter = SlidingWindowLimiter(clock=lambda: now[0])
    for _ in range(5):
        assert limiter.check("login", ("client-a",)) == 0
    now[0] += 0.2
    assert limiter.check("login", ("client-a",)) == 60
    assert limiter.check("login", ("client-b",)) == 0
    assert limiter.check("documents", ("client-a",)) == 0
    now[0] += 59.8
    assert limiter.check("login", ("client-a",)) == 0


def test_bounded_storage_and_expired_cleanup():
    now = [0.0]
    limiter = SlidingWindowLimiter(clock=lambda: now[0], capacity=2)
    assert limiter.check("login", ("a",)) == 0
    now[0] = 10
    assert limiter.check("login", ("b",)) == 0
    assert limiter.check("login", ("c",)) == 50
    assert limiter.check("login", ("a",)) == 0
    now[0] = 60
    # The active 'a' entry is retained because it has a request at t=10.
    assert limiter.check("login", ("c",)) == 10
    now[0] = 70
    assert limiter.check("login", ("c",)) == 0
    assert len(limiter._entries) == 1


def test_concurrent_requests_are_atomic():
    limiter = SlidingWindowLimiter(clock=lambda: 0.0)
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(
            pool.map(lambda _: limiter.check("login", ("client",)), range(100))
        )
    assert results.count(0) == 5
    assert results.count(60) == 95


def test_login_throttles_before_password_or_database(monkeypatch):
    now = [0.0]
    app.state.rate_limiter = SlidingWindowLimiter(clock=lambda: now[0])
    monkeypatch.setenv("JWT_SECRET_KEY", "synthetic-signing-secret-" * 3)
    monkeypatch.setattr(
        auth,
        "connect_database",
        Mock(side_effect=AssertionError("limited request reached database")),
    )
    verify = Mock()
    monkeypatch.setattr(auth, "verify_password", verify)
    for _ in range(5):
        app.state.rate_limiter.check("login", ("testclient",))
    with TestClient(app) as client:
        response = client.post(
            "/auth/login",
            headers={"X-Forwarded-For": "203.0.113.1"},
            json={"tenant_id": "t", "username": "u", "password": "p"},
        )
    assert response.status_code == 429
    assert response.json() == {"detail": "Too many requests"}
    assert response.headers["retry-after"] == "60"
    auth.connect_database.assert_not_called()
    verify.assert_not_called()


def test_failed_login_attempts_are_counted(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "synthetic-signing-secret-" * 3)
    monkeypatch.setattr(
        auth, "connect_database", lambda settings: nullcontext(object())
    )
    monkeypatch.setattr(auth, "get_user_by_username", lambda *args: None)
    monkeypatch.setattr(auth, "_dummy_hash", lambda: "synthetic")
    verify = Mock(return_value=False)
    monkeypatch.setattr(auth, "verify_password", verify)
    with TestClient(app) as client:
        for index in range(6):
            response = client.post(
                "/auth/login",
                headers={"X-Forwarded-For": f"192.0.2.{index}"},
                json={"tenant_id": "t", "username": "u", "password": "p"},
            )
            assert response.status_code == (401 if index < 5 else 429)
    assert verify.call_count == 5


def test_protected_limits_use_user_tenant_and_prevent_expensive_calls(monkeypatch):
    now = [0.0]
    app.state.rate_limiter = SlidingWindowLimiter(clock=lambda: now[0])
    user = UserContext("alice", "tenant-a")
    app.dependency_overrides[authenticated_user] = lambda: user
    ingest, answer = Mock(), Mock()
    monkeypatch.setattr(documents, "ingest_document", ingest)
    monkeypatch.setattr(questions, "answer_question", answer)
    for _ in range(5):
        app.state.rate_limiter.check("documents", ("tenant-a", "alice"))
    for _ in range(15):
        app.state.rate_limiter.check("questions", ("tenant-a", "alice"))
    try:
        with TestClient(app) as client:
            response = client.post("/documents", files={"file": ("file.txt", b"text")})
            assert response.status_code == 429
            assert response.headers["retry-after"] == "60"
            response = client.post("/questions", json={"question": "test"})
            assert response.status_code == 429
            assert client.get("/health").status_code == 200
        ingest.assert_not_called()
        answer.assert_not_called()
        assert app.state.rate_limiter.check("questions", ("tenant-b", "alice")) == 0
        assert app.state.rate_limiter.check("questions", ("tenant-a", "bob")) == 0
    finally:
        app.dependency_overrides.pop(authenticated_user, None)


def test_questions_count_real_requests(monkeypatch):
    user = UserContext("alice", "tenant-a")
    app.dependency_overrides[authenticated_user] = lambda: user
    monkeypatch.setattr(
        questions, "EmbeddingService", lambda settings: nullcontext(object())
    )
    monkeypatch.setattr(
        questions, "GenerationService", lambda settings: nullcontext(object())
    )
    monkeypatch.setattr(
        questions, "connect_database", lambda settings: nullcontext(object())
    )
    answer = Mock(return_value=Answer("unknown", [], True))
    monkeypatch.setattr(questions, "answer_question", answer)
    try:
        with TestClient(app) as client:
            for index in range(16):
                response = client.post("/questions", json={"question": "test"})
                assert response.status_code == (200 if index < 15 else 429)
        assert answer.call_count == 15
    finally:
        app.dependency_overrides.pop(authenticated_user, None)
