"""Encode a Gemini embedding for a bound pgvector parameter."""

import math

# pgvector accumulates squared norms in float32. Stay within its normal range.
_MIN_COSINE_NORM = 2.0**-63
_MAX_COSINE_NORM = 2.0**63


def vector_parameter(embedding: list[float]) -> str:
    if len(embedding) != 768 or any(
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not -_MAX_COSINE_NORM <= value <= _MAX_COSINE_NORM
        for value in embedding
    ):
        raise ValueError("Each embedding must contain 768 finite numbers in range")
    if not _MIN_COSINE_NORM <= math.hypot(*embedding) <= _MAX_COSINE_NORM:
        raise ValueError("Cosine similarity requires a nonzero norm in float32 range")
    return "[" + ",".join(str(value) for value in embedding) + "]"
