"""Manual synthetic generation check. Uses real Gemini and local PostgreSQL."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from app.core.permissions import UserContext
from app.db.connection import connect_database
from app.db.repository import persist_document
from app.embeddings.service import EmbeddingService
from app.generation.pipeline import answer_question
from app.generation.service import GenerationService
from app.ingestion.pipeline import ingest_document


def main():
    tenant = f"smoke-{uuid4()}"
    reader = UserContext("reader", tenant)
    owner = UserContext("owner", tenant)
    foreign = UserContext("foreign", f"smoke-{uuid4()}")
    inserted = []
    try:
        with TemporaryDirectory() as directory, EmbeddingService() as embeddings:
            snapshots = []
            for name, text, user in [
                ("visible.txt", "Employees receive 20 days annual paid leave.", reader),
                ("private.txt", "Private synthetic code is BANANA-902.", owner),
                ("foreign.txt", "Foreign synthetic code is PEAR-331.", foreign),
            ]:
                path = Path(directory) / name
                path.write_text(text, encoding="utf-8")
                snapshot = ingest_document(path, user, chunk_size=256)
                vectors = embeddings.embed_documents([c.text for c in snapshot.chunks])
                with connect_database() as connection:
                    persist_document(connection, snapshot, vectors)
                inserted.append((snapshot.document.id, user.tenant_id))
                snapshots.append(snapshot)

            with connect_database() as connection, GenerationService() as generator:

                class CheckedGenerator:
                    def generate(self, question, context):
                        if "BANANA-902" in context or "PEAR-331" in context:
                            raise RuntimeError("Unauthorized source reached generation")
                        return generator.generate(question, context)

                checked = CheckedGenerator()
                answer = answer_question(
                    connection,
                    reader,
                    "How many days of annual leave?",
                    embeddings,
                    checked,
                )
                if (
                    answer.abstained
                    or not answer.citations
                    or not re.search(
                        r"\b(?:20|twenty)\s+days?\b", answer.answer, re.IGNORECASE
                    )
                    or any(
                        c.document_id != snapshots[0].document.id
                        for c in answer.citations
                    )
                ):
                    raise RuntimeError(
                        "Expected a cited answer from the visible document"
                    )
                print("Authorized answer:", answer.answer)
                print("Citations:", len(answer.citations))
                unrelated = answer_question(
                    connection,
                    reader,
                    "What is the orbital period of Neptune?",
                    embeddings,
                    checked,
                )
                print("Unrelated question abstained:", unrelated.abstained)
                if not unrelated.abstained:
                    raise RuntimeError(
                        "Model did not abstain for the unrelated question"
                    )
                print(
                    "Private and cross-tenant evidence excluded from submitted context."
                )
    finally:
        if inserted:
            with connect_database() as connection:
                for document_id, tenant_id in inserted:
                    connection.execute(
                        "DELETE FROM documents WHERE id = %s AND tenant_id = %s",
                        (document_id, tenant_id),
                    )


if __name__ == "__main__":
    main()
