import pytest

from app.core.exceptions import IngestionError
from app.core.models import Document, DocumentSegment
from app.ingestion.preprocessing import normalize_text, preprocess_document


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_normalize_line_endings(newline: str) -> None:
    assert normalize_text(f"First{newline}Second") == "First\nSecond"


def test_normalize_unicode_and_preserve_structure() -> None:
    text = "# Cafe\u0301\r\nDo NOT change!  \r\n\r\n```python\r\n    print('Hi')\r\n```"
    expected = "# Café\nDo NOT change!  \n\n```python\n    print('Hi')\n```"
    assert normalize_text(text) == expected
    assert normalize_text(normalize_text(text)) == expected


@pytest.mark.parametrize("text", ["", "  \t\n", "\r\n"])
def test_normalize_empty_and_whitespace(text: str) -> None:
    assert normalize_text(text) == text.replace("\r\n", "\n")


def test_preprocess_segments_preserves_metadata_and_input() -> None:
    document = Document(
        filename="test.pdf", text="original", id="doc", content_type="application/pdf"
    )
    document.segments = [
        DocumentSegment("doc", "Cafe\u0301\r\n", 2, 3),
        DocumentSegment("doc", "  Next\rpage  ", 4, 7),
    ]
    result = preprocess_document(document)

    assert (result.id, result.filename, result.content_type) == (
        document.id,
        document.filename,
        document.content_type,
    )
    assert result.text == "Café\n\n\n  Next\npage  "
    assert [s.text for s in result.segments] == ["Café\n", "  Next\npage  "]
    assert [
        (s.document_id, s.segment_index, s.page_number) for s in result.segments
    ] == [("doc", 2, 3), ("doc", 4, 7)]
    assert result is not document and result.segments is not document.segments
    assert all(a is not b for a, b in zip(result.segments, document.segments))
    result.segments[0].text = "changed"
    assert document.text == "original"
    assert document.segments[0].text == "Cafe\u0301\r\n"


def test_preprocess_without_segments() -> None:
    document = Document(filename="test.txt", text="Cafe\u0301\rtext")
    result = preprocess_document(document)
    assert result.text == "Café\ntext"
    assert result.segments == [] and result.segments is not document.segments
    assert document.text == "Cafe\u0301\rtext"


@pytest.mark.parametrize("segmented", [False, True])
@pytest.mark.parametrize("text", ["", " \r\n\t"])
def test_reject_no_meaningful_content(segmented: bool, text: str) -> None:
    document = Document(filename="empty.txt", text=text, id="doc")
    if segmented:
        document.segments = [DocumentSegment("doc", text, 0)]
        document.text = "stale content"
    with pytest.raises(IngestionError, match="no meaningful text"):
        preprocess_document(document)


def test_reject_inconsistent_parent() -> None:
    document = Document(filename="test.txt", text="text", id="doc")
    document.segments = [DocumentSegment("other", "text", 0)]
    with pytest.raises(IngestionError, match="does not belong"):
        preprocess_document(document)
