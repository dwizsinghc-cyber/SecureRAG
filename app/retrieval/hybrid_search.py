"""Combine authorized vector and keyword rankings with reciprocal rank fusion."""

from dataclasses import dataclass

import psycopg

from app.core.permissions import UserContext
from app.retrieval.keyword_search import KeywordSearchResult, search_keywords
from app.retrieval.vector_search import SearchResult, search_chunks


@dataclass(frozen=True)
class HybridSearchResult:
    chunk_id: str
    document_id: str
    filename: str
    text: str
    page_number: int | None
    rrf_score: float


def reciprocal_rank_fusion(
    vector_results: list[SearchResult],
    keyword_results: list[KeywordSearchResult],
    top_k: int,
) -> list[HybridSearchResult]:
    """Fuse ranked results by chunk ID, using one-based ranks and a constant of 60."""
    if type(top_k) is not int or not 1 <= top_k <= 100:
        raise ValueError("top_k must be an integer from 1 to 100")
    scores: dict[str, float] = {}
    chunks: dict[str, SearchResult | KeywordSearchResult] = {}
    for ranking in (vector_results, keyword_results):
        for rank, result in enumerate(ranking, start=1):
            chunks.setdefault(result.chunk_id, result)
            scores[result.chunk_id] = scores.get(result.chunk_id, 0.0) + 1 / (60 + rank)
    ordered_ids = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))
    return [
        HybridSearchResult(
            chunk_id,
            chunks[chunk_id].document_id,
            chunks[chunk_id].filename,
            chunks[chunk_id].text,
            chunks[chunk_id].page_number,
            scores[chunk_id],
        )
        for chunk_id in ordered_ids[:top_k]
    ]


def search_hybrid(
    connection: psycopg.Connection,
    user: UserContext,
    question: str,
    query_embedding: list[float],
    top_k: int,
) -> list[HybridSearchResult]:
    """Search both authorized rankings and return their fused top-k chunks."""
    if type(top_k) is not int or not 1 <= top_k <= 100:
        raise ValueError("top_k must be an integer from 1 to 100")
    candidates = min(2 * top_k, 100)
    vectors = search_chunks(connection, user, query_embedding, candidates)
    keywords = search_keywords(connection, user, question, candidates)
    return reciprocal_rank_fusion(vectors, keywords, top_k)
