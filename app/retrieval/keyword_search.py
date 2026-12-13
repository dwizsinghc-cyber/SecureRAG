"""Permission-aware PostgreSQL full-text keyword retrieval."""

from dataclasses import dataclass

import psycopg
from psycopg.rows import class_row

from app.core.permissions import UserContext
from app.retrieval.permissions import READ_PERMISSION_SQL


@dataclass(frozen=True)
class KeywordSearchResult:
    chunk_id: str
    document_id: str
    filename: str
    text: str
    page_number: int | None
    rank: float


_SEARCH_SQL = (
    """
WITH query AS (SELECT plainto_tsquery('english', %(query)s) AS terms)
SELECT c.id AS chunk_id, d.id AS document_id, d.filename, c.text, c.page_number,
       ts_rank(to_tsvector('english', c.text), query.terms) AS rank
FROM chunks AS c
JOIN documents AS d ON c.document_id = d.id
CROSS JOIN query
WHERE to_tsvector('english', c.text) @@ query.terms
AND
"""
    + READ_PERMISSION_SQL
    + """
ORDER BY rank DESC, c.id ASC
LIMIT %(top_k)s
"""
)


def search_keywords(
    connection: psycopg.Connection, user: UserContext, query: str, top_k: int
) -> list[KeywordSearchResult]:
    """Return up to top_k matching chunks authorized for the trusted user."""
    if not isinstance(user, UserContext):
        raise TypeError("A trusted user context is required")
    if type(top_k) is not int or not 1 <= top_k <= 100:
        raise ValueError("top_k must be an integer from 1 to 100")
    if not isinstance(query, str):
        raise TypeError("Query must be a string")
    if not query.strip():
        return []
    parameters = {
        "query": query,
        "tenant_id": user.tenant_id,
        "user_id": user.user_id,
        "roles": sorted(user.roles),
        "top_k": top_k,
    }
    with connection.cursor(row_factory=class_row(KeywordSearchResult)) as cursor:
        cursor.execute(_SEARCH_SQL, parameters)
        return cursor.fetchall()
