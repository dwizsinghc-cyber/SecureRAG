import math
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.config import Settings, load_settings
from app.core.exceptions import ConfigurationError, EmbeddingError
from app.embeddings import service as embedding_module
from app.embeddings.service import EmbeddingService


def settings(**kwargs):
    return Settings("app", "testing", "INFO", **kwargs)


def fake_client():
    client = Mock()
    client.models.count_tokens.return_value = SimpleNamespace(total_tokens=5)
    client.models.embed_content.side_effect = lambda **kwargs: SimpleNamespace(
        embeddings=[
            SimpleNamespace(values=[float(len(text)), 1.0] + [0.0] * 766)
            for text in kwargs["contents"]
        ]
    )
    return client


def test_batches_order_task_type_and_normalization():
    client = fake_client()
    service = EmbeddingService(settings(embedding_batch_size=2), client=client)
    vectors = service.embed_documents(["a", "bb", "ccc"])
    assert len(vectors) == 3
    assert all(math.isclose(math.hypot(*vector), 1) for vector in vectors)
    assert vectors[0][0] < vectors[1][0] < vectors[2][0]
    calls = client.models.embed_content.call_args_list
    assert [call.kwargs["contents"] for call in calls] == [["a", "bb"], ["ccc"]]
    assert all(
        call.kwargs["config"].task_type == "RETRIEVAL_DOCUMENT"
        and call.kwargs["config"].output_dimensionality == 768
        for call in calls
    )
    service.embed_query("query")
    assert (
        client.models.embed_content.call_args.kwargs["config"].task_type
        == "RETRIEVAL_QUERY"
    )


def test_empty_and_invalid_inputs_do_not_call_provider():
    client = fake_client()
    service = EmbeddingService(settings(), client=client)
    assert service.embed_documents([]) == []
    with pytest.raises(EmbeddingError):
        service.embed_documents(["valid", "  "])
    client.models.count_tokens.assert_not_called()
    client.models.embed_content.assert_not_called()


@pytest.mark.parametrize(
    "values", [[1.0], [0.0] * 768, [float("nan")] * 768, [float("inf")] * 768]
)
def test_invalid_vectors_rejected(values):
    client = fake_client()
    client.models.embed_content.side_effect = None
    client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=values)]
    )
    with pytest.raises(EmbeddingError):
        EmbeddingService(settings(), client=client).embed_query("text")


def test_invalid_response_count_rejected():
    client = fake_client()
    client.models.embed_content.side_effect = None
    client.models.embed_content.return_value = SimpleNamespace(embeddings=[])
    with pytest.raises(EmbeddingError):
        EmbeddingService(settings(), client=client).embed_query("text")


def test_provider_errors_are_sanitized_and_later_batch_fails():
    client = fake_client()
    vector = SimpleNamespace(embeddings=[SimpleNamespace(values=[1.0] * 768)])
    client.models.embed_content.side_effect = [
        vector,
        RuntimeError("secret input and api key"),
    ]
    with pytest.raises(EmbeddingError) as exc:
        EmbeddingService(
            settings(embedding_batch_size=1), client=client
        ).embed_documents(["first", "second"])
    assert "secret" not in str(exc.value)
    assert exc.value.__cause__ is None
    assert client.models.embed_content.call_count == 2


def test_oversize_token_count_rejected_before_embeddings():
    client = fake_client()
    client.models.count_tokens.return_value = SimpleNamespace(total_tokens=2041)
    with pytest.raises(EmbeddingError):
        EmbeddingService(settings(), client=client).embed_query("text")
    client.models.embed_content.assert_not_called()


def test_missing_credentials_and_secret_repr(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ConfigurationError):
        EmbeddingService(settings())
    monkeypatch.setenv("GEMINI_API_KEY", "private-value")
    assert "private-value" not in repr(load_settings())


def test_injected_client_is_not_closed():
    client = fake_client()
    with EmbeddingService(settings(), client=client):
        pass
    client.close.assert_not_called()


def test_owned_client_is_closed_and_requests_are_bounded(monkeypatch):
    client = fake_client()
    constructor = Mock(return_value=client)
    monkeypatch.setattr(embedding_module.genai, "Client", constructor)
    with EmbeddingService(settings(gemini_api_key="test-secret")):
        pass
    client.close.assert_called_once()
    options = constructor.call_args.kwargs["http_options"]
    assert constructor.call_args.kwargs["enterprise"] is False
    assert options.timeout == 30000 and options.retry_options.attempts == 1


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("EMBEDDING_MODEL", "other"),
        ("EMBEDDING_DIMENSIONS", "0"),
        ("EMBEDDING_BATCH_SIZE", "101"),
        ("EMBEDDING_BATCH_SIZE", "bad"),
    ],
)
def test_invalid_environment_configuration(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigurationError):
        load_settings()
