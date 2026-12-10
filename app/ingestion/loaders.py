from pathlib import Path

import pymupdf

from app.core.exceptions import IngestionError, UnsupportedFileTypeError
from app.core.models import Document, DocumentSegment

SUPPORTED_FILE_TYPES = {
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".pdf": "application/pdf",
}

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_PDF_PAGES = 500
MAX_EXTRACTED_CHARACTERS = 5_000_000


def _validate_file(path: Path) -> None:
    """Validate a local file before attempting extraction."""

    try:
        if not path.is_file():
            raise IngestionError("File does not exist or is not a regular file")

        if path.suffix.lower() not in SUPPORTED_FILE_TYPES:
            raise UnsupportedFileTypeError("Unsupported file type")

        file_size = path.stat().st_size

        if file_size == 0:
            raise IngestionError("File is empty")

        if file_size > MAX_FILE_SIZE:
            raise IngestionError("File exceeds the maximum allowed size")

    except OSError as exc:
        raise IngestionError("Unable to access file") from exc


def _load_text_file(path: Path) -> Document:
    """Extract text from a UTF-8 TXT or Markdown file."""

    try:
        with path.open("rb") as file:
            data = file.read(MAX_FILE_SIZE + 1)

        if len(data) > MAX_FILE_SIZE:
            raise IngestionError("File exceeds the maximum allowed size")

        text = data.decode("utf-8-sig")
        text = text.replace("\r\n", "\n").replace("\r", "\n")

    except (OSError, UnicodeDecodeError) as exc:
        raise IngestionError("Unable to read UTF-8 text file") from exc

    if "\x00" in text:
        raise IngestionError("Text file contains null characters")

    if not text.strip():
        raise IngestionError("Document contains no extractable text")

    if len(text) > MAX_EXTRACTED_CHARACTERS:
        raise IngestionError("Extracted text exceeds the allowed limit")

    document = Document(
        filename=path.name,
        text=text,
        content_type=SUPPORTED_FILE_TYPES[path.suffix.lower()],
    )

    document.segments.append(
        DocumentSegment(
            document_id=document.id,
            text=text,
            segment_index=0,
        )
    )

    return document


def _load_pdf(path: Path) -> Document:
    """Extract text from a PDF while preserving page information."""

    extracted_pages: list[tuple[int, str]] = []
    total_characters = 0

    try:
        with path.open("rb") as file:
            data = file.read(MAX_FILE_SIZE + 1)

        if len(data) > MAX_FILE_SIZE:
            raise IngestionError("File exceeds the maximum allowed size")

        if not data.startswith(b"%PDF-"):
            raise IngestionError("Invalid PDF header")

        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise IngestionError("Password-protected PDFs are unsupported")

            if pdf.page_count > MAX_PDF_PAGES:
                raise IngestionError("PDF exceeds the maximum page count")

            for page_number, page in enumerate(pdf, start=1):
                text = page.get_text("text", sort=True)

                if text.strip():
                    total_characters += len(text)

                    if total_characters > MAX_EXTRACTED_CHARACTERS:
                        raise IngestionError("Extracted text exceeds the allowed limit")

                    extracted_pages.append((page_number, text))

    except (OSError, RuntimeError, ValueError) as exc:
        raise IngestionError("Unable to extract PDF content") from exc

    if not extracted_pages:
        raise IngestionError("PDF contains no extractable text")

    document = Document(
        filename=path.name,
        text="\n\n".join(text for _, text in extracted_pages),
        content_type="application/pdf",
    )

    for segment_index, (page_number, text) in enumerate(extracted_pages):
        document.segments.append(
            DocumentSegment(
                document_id=document.id,
                text=text,
                segment_index=segment_index,
                page_number=page_number,
            )
        )

    return document


def load_document(file_path: str | Path) -> Document:
    """Load a supported document and preserve its source metadata."""

    path = Path(file_path)

    _validate_file(path)

    if path.suffix.lower() == ".pdf":
        return _load_pdf(path)

    return _load_text_file(path)
