from unittest.mock import Mock

import pytest

from app.core.permissions import UserContext
from app.retrieval.keyword_search import search_keywords


def test_empty_and_invalid_input_do_not_query_database():
    connection = Mock()
    user = UserContext("reader", "tenant")
    assert search_keywords(connection, user, "", 5) == []
    assert search_keywords(connection, user, "   ", 5) == []
    with pytest.raises(TypeError):
        search_keywords(connection, None, "budget", 5)
    with pytest.raises(ValueError):
        search_keywords(connection, user, "budget", 0)
    connection.cursor.assert_not_called()
