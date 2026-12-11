"""Fingerprint normalized structured content and match trusted candidates."""

import hashlib
import json
from collections.abc import Iterable

from app.core.exceptions import IngestionError
from app.core.models import Document
from app.ingestion.preprocessing import preprocess_document


def compute_content_hash(document: Document) -> str:
    """Hash normalized structured extracted content, not file bytes or meaning."""
    previous_index = -1
    for segment in document.segments:
        if segment.document_id != document.id:
            raise IngestionError("Segment does not belong to document")
        if segment.segment_index <= previous_index:
            raise IngestionError(
                "Segment indices must be unique and in increasing order"
            )
        previous_index = segment.segment_index

    normalized = preprocess_document(document)
    content: dict[str, object]
    if normalized.segments:
        content = {
            "kind": "segmented",
            "segments": [
                {
                    "text": segment.text,
                    "segment_index": segment.segment_index,
                    "page_number": segment.page_number,
                }
                for segment in normalized.segments
            ],
        }
    else:
        content = {"kind": "unsegmented", "text": normalized.text}

    payload = {
        "version": 1,
        "content_type": normalized.content_type,
        "content": content,
    }
    serialized = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def find_duplicate_ids(document: Document, candidates: Iterable[Document]) -> list[str]:
    """Match caller-scoped candidates; this is not an authorization mechanism."""
    target_hash = compute_content_hash(document)
    matches: list[str] = []
    matched_ids: set[str] = set()
    for candidate in candidates:
        if candidate.id == document.id:
            continue
        candidate_hash = compute_content_hash(candidate)
        if candidate_hash == target_hash and candidate.id not in matched_ids:
            matches.append(candidate.id)
            matched_ids.add(candidate.id)
    return matches
