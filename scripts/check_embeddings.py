"""Manual synthetic-data smoke test; run with python -m scripts.check_embeddings."""

import math

from app.embeddings.service import EmbeddingService

DOCUMENTS = [
    "Employees receive 20 days of annual paid leave.",
    "Staff members can request vacation time.",
    "Database backups are performed every night.",
]
QUERY = "How many holidays can I take from work?"


def main() -> None:
    with EmbeddingService() as service:
        documents = service.embed_documents(DOCUMENTS)
        query = service.embed_query(QUERY)
        print(f"Model: {service.settings.embedding_model}")
        print(f"Dimensions: {len(query)}")
        print(f"Query magnitude: {math.hypot(*query):.6f}")
        print(
            "Document magnitudes:",
            ", ".join(f"{math.hypot(*vector):.6f}" for vector in documents),
        )
        ranked = sorted(
            (
                (sum(a * b for a, b in zip(query, vector)), text)
                for text, vector in zip(DOCUMENTS, documents)
            ),
            reverse=True,
        )
        for rank, (score, text) in enumerate(ranked, 1):
            print(f"{rank}. {score:.6f} — {text}")


if __name__ == "__main__":
    main()
