"""Manual ingestion-to-retrieval check with synthetic documents and real Gemini."""

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from app.core.permissions import UserContext
from app.db.connection import connect_database
from app.db.repository import persist_document
from app.embeddings.service import EmbeddingService
from app.ingestion.pipeline import ingest_document
from app.retrieval.vector_search import search_chunks


def main() -> None:
    tenant = f"smoke-{uuid4()}"
    reader = UserContext("reader", tenant)
    manager = UserContext("manager", tenant)
    question = "How many days of paid annual leave do employees receive?"
    with TemporaryDirectory() as directory:
        handbook = Path(directory) / "handbook.txt"
        handbook.write_text(
            "Staff can review benefits in the handbook.", encoding="utf-8"
        )
        policy = Path(directory) / "leave-policy.txt"
        policy.write_text(f"{question} Employees receive 20 days.", encoding="utf-8")
        visible = ingest_document(handbook, reader, chunk_size=256)
        private = ingest_document(policy, manager, chunk_size=256)

    snapshots = [visible, private]
    with EmbeddingService() as service:
        embeddings = [
            service.embed_documents([chunk.text for chunk in snapshot.chunks])
            for snapshot in snapshots
        ]
        query = service.embed_query(question)

    inserted = []
    try:
        with connect_database() as connection:
            for snapshot, vectors in zip(snapshots, embeddings, strict=True):
                persist_document(connection, snapshot, vectors)
                inserted.append(snapshot.document.id)
            manager_hits = search_chunks(connection, manager, query, 5)
            reader_hits = search_chunks(connection, reader, query, 5)
            if [hit.document_id for hit in manager_hits] != [private.document.id]:
                raise RuntimeError(
                    "Manager could not retrieve the synthetic leave policy"
                )
            if [hit.document_id for hit in reader_hits] != [visible.document.id]:
                raise RuntimeError("Reader results failed the permission check")
            print(
                f"Reader result: {reader_hits[0].filename} ({reader_hits[0].similarity:.6f})"
            )
            print("The exact-question document was visible only to its owner.")
    finally:
        if inserted:
            with connect_database() as connection:
                connection.execute(
                    "DELETE FROM documents WHERE tenant_id = %s AND id = ANY(%s::text[])",
                    (tenant, inserted),
                )


if __name__ == "__main__":
    main()
