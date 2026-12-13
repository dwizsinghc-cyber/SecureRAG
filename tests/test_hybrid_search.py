from unittest.mock import Mock, patch

import pytest

from app.core.permissions import UserContext
from app.retrieval.hybrid_search import reciprocal_rank_fusion, search_hybrid
from app.retrieval.keyword_search import KeywordSearchResult
from app.retrieval.vector_search import SearchResult


def vector(chunk_id):
    return SearchResult(chunk_id, "doc", "file.txt", "evidence", None, 0.8)


def keyword(chunk_id):
    return KeywordSearchResult(chunk_id, "doc", "file.txt", "evidence", None, 0.2)


def test_rrf_scores_deduplication_ties_and_top_k():
    results = reciprocal_rank_fusion(
        [vector("b"), vector("shared"), vector("a")],
        [keyword("shared"), keyword("a"), keyword("b")],
        2,
    )
    assert [result.chunk_id for result in results] == ["shared", "b"]
    assert [result.rrf_score for result in results] == pytest.approx(
        [1 / 62 + 1 / 61, 1 / 61 + 1 / 63]
    )
    tied = reciprocal_rank_fusion([vector("b")], [keyword("a")], 2)
    assert [result.chunk_id for result in tied] == ["a", "b"]
    assert len(reciprocal_rank_fusion([vector("x")], [keyword("x")], 5)) == 1


def test_empty_rankings_and_candidate_limit():
    assert reciprocal_rank_fusion([], [], 5) == []
    assert reciprocal_rank_fusion([], [keyword("a")], 5)[0].rrf_score == 1 / 61
    assert reciprocal_rank_fusion([vector("b")], [], 5)[0].chunk_id == "b"
    user = UserContext("reader", "tenant")
    connection = Mock()
    with (
        patch("app.retrieval.hybrid_search.search_chunks", return_value=[]) as vectors,
        patch(
            "app.retrieval.hybrid_search.search_keywords", return_value=[]
        ) as keywords,
    ):
        assert search_hybrid(connection, user, "question", [1.0], 75) == []
    assert vectors.call_args.args[-1] == keywords.call_args.args[-1] == 100
    with pytest.raises(ValueError, match="top_k"):
        reciprocal_rank_fusion([], [], 0)
