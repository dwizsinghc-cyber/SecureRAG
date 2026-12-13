"""Synchronous Gemini Developer API embeddings for trusted synthetic data."""

import math
from typing import Any, Self

from google import genai
from google.genai import types

from app.core.config import Settings, load_settings
from app.core.exceptions import ConfigurationError, EmbeddingError

# The model limit is 2,048 tokens; reserve eight tokens for model overhead.
MAX_INPUT_TOKENS = 2040


class EmbeddingService:
    """Reuse one client; injected clients remain owned by their caller."""

    def __init__(self, settings: Settings | None = None, *, client: Any = None) -> None:
        self.settings = settings if settings is not None else load_settings()
        if (
            self.settings.embedding_model != "gemini-embedding-001"
            or self.settings.embedding_dimensions != 768
            or not 1 <= self.settings.embedding_batch_size <= 100
        ):
            raise ConfigurationError("Invalid embedding configuration")
        self._owns_client = client is None
        if client is None:
            if not self.settings.gemini_api_key:
                raise ConfigurationError("GEMINI_API_KEY is required for a real client")
            try:
                client = genai.Client(
                    enterprise=False,
                    api_key=self.settings.gemini_api_key,
                    http_options=types.HttpOptions(
                        timeout=30000,
                        retry_options=types.HttpRetryOptions(attempts=1),
                    ),
                )
            except Exception:  # noqa: BLE001 — provider errors may contain secrets
                raise EmbeddingError(
                    "Unable to initialize embedding provider"
                ) from None
        self._client = client

    def close(self) -> None:
        """Close the client only when this service created it."""
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed document texts in order, without returning partial results."""
        return self._embed(texts, "RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> list[float]:
        """Embed one retrieval query."""
        return self._embed([text], "RETRIEVAL_QUERY")[0]

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise EmbeddingError("Embedding inputs must be nonempty text")
        if not texts:
            return []

        try:
            for text in texts:
                count = self._client.models.count_tokens(
                    model=self.settings.embedding_model, contents=text
                )
                if (
                    type(count.total_tokens) is not int
                    or not 0 <= count.total_tokens <= MAX_INPUT_TOKENS
                ):
                    raise EmbeddingError(
                        "Embedding input exceeds token limit or token count is invalid"
                    )
            result: list[list[float]] = []
            size = self.settings.embedding_batch_size
            for start in range(0, len(texts), size):
                batch = texts[start : start + size]
                response = self._client.models.embed_content(
                    model=self.settings.embedding_model,
                    contents=batch,
                    config=types.EmbedContentConfig(
                        task_type=task_type, output_dimensionality=768
                    ),
                )
                if response.embeddings is None or len(response.embeddings) != len(
                    batch
                ):
                    raise EmbeddingError(
                        "Embedding provider returned an invalid response count"
                    )
                for embedding in response.embeddings:
                    values = embedding.values
                    if (
                        values is None
                        or len(values) != 768
                        or any(
                            isinstance(value, bool)
                            or not isinstance(value, (int, float))
                            or not math.isfinite(value)
                            for value in values
                        )
                    ):
                        raise EmbeddingError(
                            "Embedding provider returned an invalid vector"
                        )
                    magnitude = math.hypot(*values)
                    if not math.isfinite(magnitude) or magnitude == 0:
                        raise EmbeddingError(
                            "Embedding provider returned an invalid vector"
                        )
                    result.append([value / magnitude for value in values])
            return result
        except EmbeddingError:
            raise
        except Exception:  # noqa: BLE001 — sanitize provider and transport errors
            raise EmbeddingError("Embedding provider request failed") from None
