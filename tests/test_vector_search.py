from unittest.mock import Mock

import pytest

from app.core.permissions import UserContext
from app.retrieval.vector_search import search_chunks


def test_invalid_search_inputs_rejected_before_sql():
    connection = Mock()
    user = UserContext("reader", "tenant")
    for vector in (
        [],
        [0.0] * 768,
        [float("nan")] * 768,
        [float("inf")] * 768,
        [1e-30] + [0.0] * 767,
        [1e30] + [0.0] * 767,
    ):
        with pytest.raises(ValueError):
            search_chunks(connection, user, vector, 1)
    for top_k in (0, 101, True, 1.5):
        with pytest.raises(ValueError, match="top_k"):
            search_chunks(connection, user, [1.0] * 768, top_k)
    with pytest.raises(TypeError, match="trusted user context"):
        search_chunks(connection, None, [1.0] * 768, 1)
    connection.cursor.assert_not_called()
