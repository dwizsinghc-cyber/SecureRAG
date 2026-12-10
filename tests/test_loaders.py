import pymupdf
import pytest

from app.core.exceptions import IngestionError, UnsupportedFileTypeError
from app.ingestion import loaders
from app.ingestion.loaders import load_document


def test_load_text_document(tmp_path):
    path = tmp_path / "policy.txt"
    path.write_text("Company leave policy", encoding="utf-8")

    document = load_document(path)

    assert document.filename == "policy.txt"
    assert document.text == "Company leave policy"
    assert document.content_type == "text/plain"
    assert len(document.segments) == 1
    assert document.segments[0].document_id == document.id
    assert document.segments[0].text == document.text
    assert document.segments[0].segment_index == 0
    assert document.segments[0].page_number is None


def test_load_markdown_document(tmp_path):
    path = tmp_path / "policy.md"
    content = "# Leave Policy\n\nEmployees receive paid leave."
    path.write_text(content, encoding="utf-8")

    document = load_document(path)

    assert document.content_type == "text/markdown"
    assert document.text == content


def test_load_uppercase_extension(tmp_path):
    path = tmp_path / "POLICY.TXT"
    path.write_text("Sample text", encoding="utf-8")

    document = load_document(path)

    assert document.content_type == "text/plain"


def test_load_utf8_bom_document(tmp_path):
    path = tmp_path / "policy.txt"
    path.write_text("Sample text", encoding="utf-8-sig")

    document = load_document(path)

    assert document.text == "Sample text"


def test_load_unicode_document(tmp_path):
    path = tmp_path / "unicode.txt"
    content = "Hello, café, नमस्ते"
    path.write_text(content, encoding="utf-8")

    document = load_document(path)

    assert document.text == content


def test_missing_file(tmp_path):
    with pytest.raises(IngestionError):
        load_document(tmp_path / "missing.txt")


def test_directory_is_rejected(tmp_path):
    with pytest.raises(IngestionError):
        load_document(tmp_path)


def test_unsupported_file_type(tmp_path):
    path = tmp_path / "policy.csv"
    path.write_text("a,b,c", encoding="utf-8")

    with pytest.raises(UnsupportedFileTypeError):
        load_document(path)


@pytest.mark.parametrize("content", ["", "   ", "\n\t"])
def test_empty_document(tmp_path, content):
    path = tmp_path / "empty.txt"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(IngestionError):
        load_document(path)


def test_invalid_text_encoding(tmp_path):
    path = tmp_path / "invalid.txt"
    path.write_bytes(b"\xff\xfe\xff")

    with pytest.raises(IngestionError):
        load_document(path)


def test_text_with_null_characters(tmp_path):
    path = tmp_path / "binary.txt"
    path.write_bytes(b"hello\x00world")

    with pytest.raises(IngestionError):
        load_document(path)


def test_file_size_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(loaders, "MAX_FILE_SIZE", 10)

    path = tmp_path / "large.txt"
    path.write_text("a" * 11, encoding="utf-8")

    with pytest.raises(IngestionError, match="maximum allowed size"):
        load_document(path)


def test_extracted_character_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(loaders, "MAX_EXTRACTED_CHARACTERS", 5)

    path = tmp_path / "policy.txt"
    path.write_text("123456", encoding="utf-8")

    with pytest.raises(IngestionError, match="Extracted text"):
        load_document(path)


def test_load_pdf_with_page_metadata(tmp_path):
    path = tmp_path / "policy.pdf"

    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((72, 72), "First page")

        pdf.new_page()

        page = pdf.new_page()
        page.insert_text((72, 72), "Third page")

        pdf.save(str(path))

    document = load_document(path)

    assert document.content_type == "application/pdf"
    assert len(document.segments) == 2

    assert "First page" in document.text
    assert "Third page" in document.text

    assert document.segments[0].page_number == 1
    assert document.segments[1].page_number == 3

    assert document.segments[0].segment_index == 0
    assert document.segments[1].segment_index == 1

    assert all(segment.document_id == document.id for segment in document.segments)


def test_invalid_pdf_header(tmp_path):
    path = tmp_path / "fake.pdf"
    path.write_text("Not a PDF", encoding="utf-8")

    with pytest.raises(IngestionError, match="Invalid PDF header"):
        load_document(path)


def test_corrupted_pdf(tmp_path):
    path = tmp_path / "corrupted.pdf"
    path.write_bytes(b"%PDF-1.7\nInvalid PDF content")

    with pytest.raises(IngestionError):
        load_document(path)


def test_pdf_without_text(tmp_path):
    path = tmp_path / "blank.pdf"

    with pymupdf.open() as pdf:
        pdf.new_page()
        pdf.save(str(path))

    with pytest.raises(IngestionError, match="no extractable text"):
        load_document(path)


def test_pdf_page_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(loaders, "MAX_PDF_PAGES", 1)

    path = tmp_path / "large.pdf"

    with pymupdf.open() as pdf:
        pdf.new_page()
        pdf.new_page()
        pdf.save(str(path))

    with pytest.raises(IngestionError, match="maximum page count"):
        load_document(path)


def test_password_protected_pdf(tmp_path):
    path = tmp_path / "protected.pdf"

    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((72, 72), "Protected text")

        pdf.save(
            str(path),
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            owner_pw="owner-password",
            user_pw="user-password",
        )

    with pytest.raises(IngestionError, match="Password-protected"):
        load_document(path)


@pytest.mark.parametrize(
    "newline",
    ["\n", "\r\n", "\r"],
)
def test_load_document_normalizes_line_endings(tmp_path, newline):
    path = tmp_path / "policy.txt"

    content = f"First line{newline}Second line"
    path.write_bytes(content.encode("utf-8"))

    document = load_document(path)

    assert document.text == "First line\nSecond line"
    assert document.segments[0].text == document.text
