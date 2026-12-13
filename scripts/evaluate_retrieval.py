"""Evaluate retrieval on isolated synthetic fixtures using live embeddings."""

from uuid import uuid4

from psycopg import sql

from app.db.connection import connect_database, initialize_schema
from app.db.vectors import vector_parameter
from app.embeddings.service import EmbeddingService
from app.retrieval.hybrid_search import search_hybrid
from app.retrieval.keyword_search import search_keywords
from app.retrieval.vector_search import search_chunks
from scripts.evaluation_data import ALLOWED_DOCUMENTS, DOCUMENTS, QUESTIONS, USERS

TOP_K = 5


def ranked_documents(chunk_document_ids: list[str], k: int = TOP_K) -> list[str]:
    """Deduplicate document IDs within the original top-k chunks, in order."""
    return list(dict.fromkeys(chunk_document_ids[:k]))


def recall_at_k(
    chunk_document_ids: list[str], relevant: set[str], k: int = TOP_K
) -> float:
    """Return the fraction of relevant documents found; empty labels score zero."""
    if not relevant:
        return 0.0
    return len(set(ranked_documents(chunk_document_ids, k)) & relevant) / len(relevant)


def reciprocal_rank_at_k(
    chunk_document_ids: list[str], relevant: set[str], k: int = TOP_K
) -> float:
    """Return reciprocal rank of the first relevant deduplicated document."""
    for rank, document_id in enumerate(ranked_documents(chunk_document_ids, k), 1):
        if document_id in relevant:
            return 1 / rank
    return 0.0


def mean_reciprocal_rank(ranks: list[float]) -> float:
    return sum(ranks) / len(ranks) if ranks else 0.0


def unauthorized_count(chunk_document_ids: list[str], allowed: frozenset[str]) -> int:
    """Count returned chunks whose document is absent from the fixture allowlist."""
    return sum(document_id not in allowed for document_id in chunk_document_ids[:TOP_K])


def main() -> None:
    # Fetch all embeddings before starting the database transaction.
    with EmbeddingService() as embedder:
        document_vectors = embedder.embed_documents([doc[1] for doc in DOCUMENTS])
        query_vectors = [embedder.embed_query(item[1]) for item in QUESTIONS]

    totals = {
        name: {"recall": [], "rr": [], "leaks": 0}
        for name in ("vector", "keyword", "hybrid")
    }
    schema_name = "eval_securerag_" + uuid4().hex
    with connect_database() as connection:
        try:
            connection.execute(
                sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema_name))
            )
            connection.execute(
                sql.SQL("SET LOCAL search_path TO {}, public").format(
                    sql.Identifier(schema_name)
                )
            )
            initialize_schema(connection)
            for doc, vector in zip(DOCUMENTS, document_vectors, strict=True):
                doc_id, text, tenant, owner, user_grant, role_grant = doc
                connection.execute(
                    "INSERT INTO documents (id, filename, text, content_type, content_hash, tenant_id, owner_id) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (
                        doc_id,
                        doc_id + ".txt",
                        text,
                        "text/plain",
                        "synthetic",
                        tenant,
                        owner,
                    ),
                )
                connection.execute(
                    "INSERT INTO chunks (id, document_id, chunk_index, text, embedding) VALUES (%s, %s, 0, %s, %s::vector)",
                    ("chunk-" + doc_id, doc_id, text, vector_parameter(vector)),
                )
                for grant_type, grantee in (("user", user_grant), ("role", role_grant)):
                    if grantee:
                        connection.execute(
                            "INSERT INTO document_grants (document_id, grant_type, grantee) VALUES (%s, %s, %s)",
                            (doc_id, grant_type, grantee),
                        )

            for (_, question, user_name, relevant), embedding in zip(
                QUESTIONS, query_vectors, strict=True
            ):
                user = USERS[user_name]
                results = {
                    "vector": search_chunks(connection, user, embedding, TOP_K),
                    "keyword": search_keywords(connection, user, question, TOP_K),
                    "hybrid": search_hybrid(
                        connection, user, question, embedding, TOP_K
                    ),
                }
                for name, hits in results.items():
                    ids = [hit.document_id for hit in hits]
                    totals[name]["leaks"] += unauthorized_count(
                        ids, ALLOWED_DOCUMENTS[user_name]
                    )
                    # No relevant authorized document: assess leakage, not retrieval quality.
                    if relevant:
                        totals[name]["recall"].append(recall_at_k(ids, relevant))
                        totals[name]["rr"].append(reciprocal_rank_at_k(ids, relevant))
        finally:
            # Schema and all fixtures exist only in this transaction.
            connection.rollback()

    print("Method     Recall@5   MRR@5   Unauthorized chunks")
    for name, values in totals.items():
        recall = sum(values["recall"]) / len(values["recall"])
        print(
            f"{name:<10} {recall:>8.3f} {mean_reciprocal_rank(values['rr']):>7.3f} {values['leaks']:>21}"
        )
    print("Quality scores exclude cases with no authorized relevant documents.")


if __name__ == "__main__":
    main()
