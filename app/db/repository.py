"""Transactional persistence of document snapshots and their embeddings."""

import psycopg
from psycopg.pq import TransactionStatus

from app.db.vectors import vector_parameter
from app.ingestion.fingerprints import compute_content_hash
from app.ingestion.pipeline import IngestionResult


def persist_document(
    connection: psycopg.Connection,
    result: IngestionResult,
    embeddings: list[list[float]],
) -> None:
    """Persist one snapshot atomically; the caller supplies an idle connection."""
    document = result.document
    permissions = result.permissions
    if connection.info.transaction_status != TransactionStatus.IDLE:
        raise ValueError("Database connection must be idle before persistence")
    if permissions.document_id != document.id:
        raise ValueError("Permissions do not match document")
    if result.content_hash != compute_content_hash(document):
        raise ValueError("Content fingerprint does not match document")
    if len(result.chunks) != len(embeddings) or not result.chunks:
        raise ValueError("Embedding count must match a nonempty chunk list")

    segments = {segment.segment_index: segment for segment in document.segments}
    for chunk in result.chunks:
        if chunk.document_id != document.id:
            raise ValueError("Chunk does not belong to document")
        if segments:
            segment = segments.get(chunk.segment_index)
            if (
                segment is None
                or segment.page_number != chunk.page_number
                or chunk.text not in segment.text
            ):
                raise ValueError(
                    "Chunk source metadata or text does not match its segment"
                )
        elif (
            chunk.segment_index is not None
            or chunk.page_number is not None
            or chunk.text not in document.text
        ):
            raise ValueError("Chunk source metadata or text does not match document")

    with connection.transaction():
        connection.execute(
            "INSERT INTO documents (id, filename, text, content_type, content_hash, tenant_id, owner_id) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                document.id,
                document.filename,
                document.text,
                document.content_type,
                result.content_hash,
                permissions.tenant_id,
                permissions.owner_id,
            ),
        )
        for segment in document.segments:
            connection.execute(
                "INSERT INTO document_segments (document_id, segment_index, page_number, text) VALUES (%s, %s, %s, %s)",
                (document.id, segment.segment_index, segment.page_number, segment.text),
            )
        for grant_type, grantees in (
            ("user", permissions.allowed_user_ids),
            ("role", permissions.allowed_roles),
        ):
            for grantee in sorted(grantees):
                connection.execute(
                    "INSERT INTO document_grants (document_id, grant_type, grantee) VALUES (%s, %s, %s)",
                    (document.id, grant_type, grantee),
                )
        for chunk, embedding in zip(result.chunks, embeddings, strict=True):
            connection.execute(
                "INSERT INTO chunks (id, document_id, chunk_index, text, segment_index, page_number, embedding) VALUES (%s, %s, %s, %s, %s, %s, %s::vector)",
                (
                    chunk.id,
                    document.id,
                    chunk.chunk_index,
                    chunk.text,
                    chunk.segment_index,
                    chunk.page_number,
                    vector_parameter(embedding),
                ),
            )
