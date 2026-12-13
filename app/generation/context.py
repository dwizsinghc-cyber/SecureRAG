"""Recheck access and build a bounded JSON evidence context."""

import json
from dataclasses import replace

import psycopg

from app.core.exceptions import AuthorizationRecheckError
from app.core.permissions import UserContext
from app.generation.models import Citation
from app.retrieval.hybrid_search import HybridSearchResult
from app.retrieval.vector_search import SearchResult


def recheck_sources(
    connection, user: UserContext, hits: list[HybridSearchResult] | list[SearchResult]
) -> list[HybridSearchResult] | list[SearchResult]:
    if not hits:
        return []
    try:
        rows = connection.execute(
            """
            SELECT c.id, d.id, d.filename, c.text, c.page_number
            FROM chunks c JOIN documents d ON c.document_id = d.id
            WHERE c.id = ANY(%s::text[]) AND d.tenant_id = %s AND (
                d.owner_id = %s OR EXISTS (
                    SELECT 1 FROM document_grants g WHERE g.document_id = d.id
                    AND g.grant_type = 'user' AND g.grantee = %s
                ) OR EXISTS (
                    SELECT 1 FROM document_grants g WHERE g.document_id = d.id
                    AND g.grant_type = 'role' AND g.grantee = ANY(%s::text[])
                )
            )
            """,
            (
                [hit.chunk_id for hit in hits],
                user.tenant_id,
                user.user_id,
                user.user_id,
                sorted(user.roles),
            ),
        ).fetchall()
    except psycopg.Error:
        raise AuthorizationRecheckError("Unable to recheck document access") from None
    current = {row[0]: row for row in rows}
    return [
        replace(
            hit,
            document_id=current[hit.chunk_id][1],
            filename=current[hit.chunk_id][2],
            text=current[hit.chunk_id][3],
            page_number=current[hit.chunk_id][4],
        )
        for hit in hits
        if hit.chunk_id in current and current[hit.chunk_id][1] == hit.document_id
    ]


def build_context(
    hits: list[HybridSearchResult] | list[SearchResult], limit: int
) -> tuple[str, dict[str, Citation]]:
    sources = []
    citations = {}
    for hit in hits:
        if not hit.text.strip():
            continue
        source_id = f"S{len(sources) + 1}"
        source = {
            "source_id": source_id,
            "filename": hit.filename,
            "page_number": hit.page_number,
            "text": hit.text,
        }
        candidate = json.dumps(sources + [source], ensure_ascii=True)
        if len(candidate) > limit:
            continue
        sources.append(source)
        citations[source_id] = Citation(
            source_id, hit.chunk_id, hit.document_id, hit.filename, hit.page_number
        )
    return json.dumps(sources, ensure_ascii=True), citations
