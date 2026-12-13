"""Opt-in integration tests using isolated, disposable PostgreSQL schemas."""

import os
from dataclasses import replace
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

from app.core.models import Chunk, Document, DocumentSegment
from app.core.permissions import DocumentPermissions, UserContext, can_read_document
from app.db.connection import connect_database, initialize_schema
from app.db.repository import persist_document
from app.generation.context import recheck_sources
from app.ingestion.fingerprints import compute_content_hash
from app.ingestion.pipeline import IngestionResult
from app.retrieval.vector_search import search_chunks

pytestmark = pytest.mark.skipif(
    os.getenv("SECURERAG_DB_TESTS") != "1",
    reason="Set SECURERAG_DB_TESTS=1 for PostgreSQL tests",
)


@pytest.fixture
def isolated_schema():
    name = "test_securerag_" + uuid4().hex
    with connect_database() as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {} ").format(sql.Identifier(name)))
    try:
        yield name
    finally:
        # This name was randomly generated and this test created the schema.
        with connect_database() as connection:
            connection.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(name))
            )


def open_in_schema(name):
    connection = connect_database()
    connection.execute(
        sql.SQL("SET search_path TO {}, public").format(sql.Identifier(name))
    )
    connection.commit()
    return connection


def sample_result():
    document = Document("synthetic.txt", "alpha beta", id=str(uuid4()))
    document.segments = [DocumentSegment(document.id, document.text, 0, 3)]
    permissions = DocumentPermissions(
        document.id, "tenant", "owner", frozenset({"reader"}), frozenset({"staff"})
    )
    chunks = [
        Chunk(document.id, "alpha", 0, segment_index=0, page_number=3),
        Chunk(document.id, " beta", 1, segment_index=0, page_number=3),
    ]
    return IngestionResult(
        document, compute_content_hash(document), permissions, chunks
    )


def test_persistence_and_fresh_connection(isolated_schema):
    result = sample_result()
    embeddings = [[1.0] + [0.0] * 767, [0.0, 1.0] + [0.0] * 766]
    with open_in_schema(isolated_schema) as connection:
        initialize_schema(connection)
        initialize_schema(connection)
        persist_document(connection, result, embeddings)

    with open_in_schema(isolated_schema) as connection:
        row = connection.execute(
            "SELECT tenant_id, owner_id, content_hash FROM documents WHERE id = %s",
            (result.document.id,),
        ).fetchone()
        assert row == ("tenant", "owner", result.content_hash)
        grants = connection.execute(
            "SELECT grant_type, grantee FROM document_grants WHERE document_id = %s ORDER BY grant_type",
            (result.document.id,),
        ).fetchall()
        assert grants == [("role", "staff"), ("user", "reader")]
        chunks = connection.execute(
            "SELECT chunk_index, segment_index, page_number, vector_dims(embedding), embedding::text FROM chunks WHERE document_id = %s ORDER BY chunk_index",
            (result.document.id,),
        ).fetchall()
        assert [(row[0], row[1], row[2], row[3]) for row in chunks] == [
            (0, 0, 3, 768),
            (1, 0, 3, 768),
        ]
        assert chunks[0][4].startswith("[1,0,0,")
        assert connection.execute(
            "SELECT text FROM document_segments WHERE document_id = %s",
            (result.document.id,),
        ).fetchone() == ("alpha beta",)


def test_transaction_rollback_and_foreign_key(isolated_schema):
    first, second = sample_result(), sample_result()
    second.chunks[1].id = first.chunks[0].id
    vectors = [[1.0] + [0.0] * 767] * 2
    with open_in_schema(isolated_schema) as connection:
        initialize_schema(connection)
        persist_document(connection, first, vectors)
        with pytest.raises(psycopg.errors.UniqueViolation):
            persist_document(connection, second, vectors)

    with open_in_schema(isolated_schema) as connection:
        for table in ("documents", "document_segments", "document_grants", "chunks"):
            key = "id" if table == "documents" else "document_id"
            query = sql.SQL("SELECT count(*) FROM {} WHERE {} = %s").format(
                sql.Identifier(table), sql.Identifier(key)
            )
            assert connection.execute(query, (second.document.id,)).fetchone() == (0,)
        connection.rollback()
        with (
            pytest.raises(psycopg.errors.ForeignKeyViolation),
            connection.transaction(),
        ):
            connection.execute(
                "INSERT INTO document_grants (document_id, grant_type, grantee) VALUES (%s, %s, %s)",
                ("missing", "user", "reader"),
            )


def test_invalid_snapshot_rejected(isolated_schema):
    result = sample_result()
    with open_in_schema(isolated_schema) as connection:
        initialize_schema(connection)
        with pytest.raises(ValueError, match="Embedding count"):
            persist_document(connection, result, [])
        with pytest.raises(ValueError, match="768"):
            persist_document(connection, result, [[1.0], [1.0]])
        with pytest.raises(ValueError, match="nonzero"):
            persist_document(connection, result, [[1.0] * 768, [0.0] * 768])
        with pytest.raises(ValueError, match="Permissions"):
            persist_document(
                connection,
                replace(
                    result, permissions=DocumentPermissions("other", "tenant", "owner")
                ),
                [[1.0] * 768] * 2,
            )
        result.chunks[0].document_id = "other"
        with pytest.raises(ValueError, match="Chunk"):
            persist_document(connection, result, [[1.0] * 768] * 2)


def test_retrieval_enforces_policy_before_ranking(isolated_schema):
    reader = UserContext("reader", "local", frozenset({"staff"}))
    query = [1.0, 0.0] + [0.0] * 766
    policies = [
        # Denied exact matches would occupy both slots in an unrestricted top two.
        DocumentPermissions(
            "foreign", "other", "reader", frozenset({"reader"}), reader.roles
        ),
        DocumentPermissions("private", "local", "other"),
        DocumentPermissions("shared", "local", "other", frozenset({"reader"})),
        DocumentPermissions("owned", "local", "reader"),
        DocumentPermissions("department", "local", "other", allowed_roles=reader.roles),
    ]
    coordinates = [(1, 0), (1, 0), (3, 4), (3, 4), (-1, 0)]
    with open_in_schema(isolated_schema) as connection:
        initialize_schema(connection)
        for policy, (x, y) in zip(policies, coordinates, strict=True):
            name = policy.document_id
            doc = Document(f"{name}.txt", f"Synthetic {name}", id=name)
            doc.segments = [DocumentSegment(doc.id, doc.text, 0, 2)]
            chunk = Chunk(doc.id, doc.text, 0, f"chunk-{name}", 0, 2)
            snapshot = IngestionResult(doc, compute_content_hash(doc), policy, [chunk])
            persist_document(connection, snapshot, [[x, y] + [0.0] * 766])

        hits = search_chunks(connection, reader, query, 2)
        assert [hit.chunk_id for hit in hits] == ["chunk-owned", "chunk-shared"]
        assert [hit.similarity for hit in hits] == pytest.approx([0.6, 0.6])
        assert (hits[0].filename, hits[0].text, hits[0].page_number) == (
            "owned.txt",
            "Synthetic owned",
            2,
        )
        for context in [
            reader,
            replace(reader, roles=frozenset()),
            UserContext("stranger", "local"),
        ]:
            hits = search_chunks(connection, context, query, 100)
            expected = {
                policy.document_id
                for policy in policies
                if can_read_document(context, policy.document_id, policy)
            }
            assert {hit.document_id for hit in hits} == expected


def test_generation_recheck_observes_revocation_and_current_text(isolated_schema):
    result = sample_result()
    reader = UserContext("reader", "tenant")
    with open_in_schema(isolated_schema) as connection:
        initialize_schema(connection)
        persist_document(connection, result, [[1.0] + [0.0] * 767] * 2)
        hits = search_chunks(connection, reader, [1.0] + [0.0] * 767, 5)
        connection.execute(
            "UPDATE chunks SET text = %s WHERE id = %s",
            ("new evidence", hits[0].chunk_id),
        )
        assert recheck_sources(connection, reader, hits)[0].text == "new evidence"
        connection.execute(
            "DELETE FROM document_grants WHERE document_id = %s AND grant_type = 'user'",
            (result.document.id,),
        )
        assert recheck_sources(connection, reader, hits) == []
