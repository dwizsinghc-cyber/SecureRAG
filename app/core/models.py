from dataclasses import dataclass, field
from uuid import uuid4


@dataclass
class DocumentSegment:
    """A source-level unit of extracted document text."""

    document_id: str
    text: str
    segment_index: int
    page_number: int | None = None

    def __post_init__(self) -> None:
        if self.segment_index < 0:
            raise ValueError("Segment index cannot be negative")

        if self.page_number is not None and self.page_number < 1:
            raise ValueError("Page number must be positive")


@dataclass
class Document:
    """A document and its extracted content."""

    filename: str
    text: str
    id: str = field(default_factory=lambda: str(uuid4()))
    content_type: str = "text/plain"
    segments: list[DocumentSegment] = field(default_factory=list)


@dataclass
class Chunk:
    """A searchable passage derived from a document."""

    document_id: str
    text: str
    chunk_index: int
    id: str = field(default_factory=lambda: str(uuid4()))
    segment_index: int | None = None
    page_number: int | None = None

    def __post_init__(self) -> None:
        if self.chunk_index < 0:
            raise ValueError("Chunk index cannot be negative")

        if self.segment_index is not None and self.segment_index < 0:
            raise ValueError("Segment index cannot be negative")

        if self.page_number is not None and self.page_number < 1:
            raise ValueError("Page number must be positive")
