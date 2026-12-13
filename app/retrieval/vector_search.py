"""Exact cosine search over chunks visible to a trusted user."""

from dataclasses import dataclass

import psycopg
from psycopg.rows import class_row

from app.core.permissions import UserContext
from app.db.vectors import vector_parameter


@dataclass(frozen=True)
class SearchResult:
    chunk_id: str
    document_id: str
    filename: str
    text: str
    page_number: int | None
    similarity: float


_SEARCH_SQL = """
SELECT
    c.id AS chunk_id,
    d.id AS document_id,
    d.filename,
    c.text,
    c.page_number,
    1 - (c.embedding <=> %(query_vector)s::vector) AS similarity
FROM chunks AS c
JOIN documents AS d ON c.document_id = d.id
WHERE d.tenant_id = %(tenant_id)s
AND (
    d.owner_id = %(user_id)s
    OR EXISTS (
        SELECT 1 FROM document_grants AS g
        WHERE g.document_id = d.id
          AND g.grant_type = 'user'
          AND g.grantee = %(user_id)s
    )
    OR EXISTS (
        SELECT 1 FROM document_grants AS g
        WHERE g.document_id = d.id
          AND g.grant_type = 'role'
          AND g.grantee = ANY(%(roles)s::text[])
    )
)
ORDER BY c.embedding <=> %(query_vector)s::vector ASC, c.id ASC
LIMIT %(top_k)s
"""


def search_chunks(
    connection: psycopg.Connection,
    user: UserContext,
    query_embedding: list[float],
    top_k: int,
) -> list[SearchResult]:
    """Return up to top_k authorized chunks, highest cosine similarity first."""
    if not isinstance(user, UserContext):
        raise TypeError("A trusted user context is required")
    if type(top_k) is not int or not 1 <= top_k <= 100:
        raise ValueError("top_k must be an integer from 1 to 100")
    parameters = {
        "query_vector": vector_parameter(query_embedding),
        "tenant_id": user.tenant_id,
        "user_id": user.user_id,
        "roles": sorted(user.roles),
        "top_k": top_k,
    }
    with connection.cursor(row_factory=class_row(SearchResult)) as cursor:
        cursor.execute(_SEARCH_SQL, parameters)
        return cursor.fetchall()
