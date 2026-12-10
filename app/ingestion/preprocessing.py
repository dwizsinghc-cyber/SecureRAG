"""Conservative, standalone document text preprocessing."""

import unicodedata

from app.core.exceptions import IngestionError
from app.core.models import Document, DocumentSegment


def normalize_text(text: str) -> str:
    """Normalize Unicode and line endings without changing other whitespace."""
    return unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))


def preprocess_document(document: Document) -> Document:
    """Return a normalized copy, preserving identity and segment metadata."""
    segments = []
    for segment in document.segments:
        if segment.document_id != document.id:
            raise IngestionError("Segment does not belong to document")
        segments.append(
            DocumentSegment(
                document_id=segment.document_id,
                text=normalize_text(segment.text),
                segment_index=segment.segment_index,
                page_number=segment.page_number,
            )
        )

    # Match the loader's page separator; segments are authoritative when present.
    text = (
        "\n\n".join(segment.text for segment in segments)
        if segments
        else normalize_text(document.text)
    )
    if not text.strip():
        raise IngestionError("Document contains no meaningful text")

    return Document(
        filename=document.filename,
        text=text,
        id=document.id,
        content_type=document.content_type,
        segments=segments,
    )
