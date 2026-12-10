from uuid import UUID

import pytest

from app.core.models import Chunk, Document, DocumentSegment


def test_document_creation():
    doc = Document(
        filename="policy.txt",
        text="Company policy",
    )

    assert doc.filename == "policy.txt"
    assert doc.text == "Company policy"


def test_document_id_is_valid_uuid():
    doc = Document(filename="policy.txt", text="Sample")

    assert UUID(doc.id).version == 4


def test_documents_have_unique_ids():
    doc1 = Document(filename="policy.txt", text="Sample")
    doc2 = Document(filename="policy.txt", text="Sample")

    assert doc1.id != doc2.id


def test_chunk_references_parent_document():
    doc = Document(filename="policy.txt", text="Sample")

    chunk = Chunk(
        document_id=doc.id,
        text=doc.text,
        chunk_index=0,
    )

    assert chunk.document_id == doc.id
    assert chunk.text == doc.text
    assert chunk.chunk_index == 0
    assert chunk.id != doc.id


def test_chunks_have_unique_ids():
    chunk1 = Chunk(document_id="doc1", text="First", chunk_index=0)
    chunk2 = Chunk(document_id="doc1", text="Second", chunk_index=1)

    assert chunk1.id != chunk2.id


def test_document_default_metadata():
    doc = Document(filename="policy.txt", text="Sample")

    assert doc.content_type == "text/plain"
    assert doc.segments == []


def test_documents_have_independent_segment_lists():
    doc1 = Document(filename="first.txt", text="First")
    doc2 = Document(filename="second.txt", text="Second")

    segment = DocumentSegment(
        document_id=doc1.id,
        text="First",
        segment_index=0,
    )

    doc1.segments.append(segment)

    assert len(doc1.segments) == 1
    assert doc2.segments == []


def test_document_with_pdf_segment():
    doc = Document(
        filename="policy.pdf",
        text="Leave policy",
        content_type="application/pdf",
    )

    segment = DocumentSegment(
        document_id=doc.id,
        text="Leave policy",
        segment_index=0,
        page_number=1,
    )

    doc.segments.append(segment)

    assert doc.content_type == "application/pdf"
    assert doc.segments[0].document_id == doc.id
    assert doc.segments[0].page_number == 1


def test_segment_without_page_number():
    segment = DocumentSegment(
        document_id="doc1",
        text="Plain text content",
        segment_index=0,
    )

    assert segment.page_number is None


@pytest.mark.parametrize(
    ("segment_index", "page_number"),
    [
        (-1, None),
        (0, 0),
        (0, -1),
    ],
)
def test_segment_rejects_invalid_metadata(segment_index, page_number):
    with pytest.raises(ValueError):
        DocumentSegment(
            document_id="doc1",
            text="Sample",
            segment_index=segment_index,
            page_number=page_number,
        )


def test_chunk_preserves_source_metadata():
    segment = DocumentSegment(
        document_id="doc1",
        text="Employees receive paid annual leave.",
        segment_index=1,
        page_number=3,
    )

    chunk = Chunk(
        document_id=segment.document_id,
        text="Employees receive paid annual leave.",
        chunk_index=2,
        segment_index=segment.segment_index,
        page_number=segment.page_number,
    )

    assert chunk.document_id == segment.document_id
    assert chunk.segment_index == segment.segment_index
    assert chunk.page_number == segment.page_number


@pytest.mark.parametrize(
    ("chunk_index", "segment_index", "page_number"),
    [
        (-1, None, None),
        (0, -1, None),
        (0, 0, 0),
        (0, 0, -1),
    ],
)
def test_chunk_rejects_invalid_metadata(
    chunk_index,
    segment_index,
    page_number,
):
    with pytest.raises(ValueError):
        Chunk(
            document_id="doc1",
            text="Sample",
            chunk_index=chunk_index,
            segment_index=segment_index,
            page_number=page_number,
        )
