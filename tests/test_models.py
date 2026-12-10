
from uuid import UUID

from app.core.models import Document, Chunk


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
