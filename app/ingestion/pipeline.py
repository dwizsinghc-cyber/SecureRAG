"""Synchronous ingestion for trusted local workflows."""

from dataclasses import dataclass
from pathlib import Path

from app.core.exceptions import IngestionError
from app.core.models import Chunk, Document
from app.core.permissions import DocumentPermissions, UserContext
from app.ingestion.chunking import chunk_document
from app.ingestion.fingerprints import compute_content_hash
from app.ingestion.loaders import load_document
from app.ingestion.preprocessing import preprocess_document


@dataclass
class IngestionResult:
    """In-memory snapshot; content must not change while relying on its hash.

    Document and Chunk objects remain mutable, so callers must keep the snapshot
    consistent themselves. The result provides no access enforcement.
    """

    document: Document
    content_hash: str
    permissions: DocumentPermissions
    chunks: list[Chunk]


def ingest_document(
    file_path: str | Path,
    user: UserContext,
    *,
    chunk_size: int,
    overlap: int = 0,
    strategy: str = "fixed",
) -> IngestionResult:
    """Ingest a trusted local file with an owner-only document policy.

    The caller must supply trusted identity and authorize the upload. A valid
    UserContext does not authenticate anyone. This function is not a public
    upload endpoint and does not enforce retrieval or generation permissions.
    """
    if not isinstance(user, UserContext):
        raise IngestionError("A trusted user context is required")

    document = preprocess_document(load_document(file_path))
    content_hash = compute_content_hash(document)
    permissions = DocumentPermissions(
        document_id=document.id,
        tenant_id=user.tenant_id,
        owner_id=user.user_id,
    )
    chunks = chunk_document(document, chunk_size, overlap, strategy)
    return IngestionResult(document, content_hash, permissions, chunks)
