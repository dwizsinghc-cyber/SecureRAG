"""Answer and application-controlled source metadata."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Citation:
    source_id: str
    chunk_id: str
    document_id: str
    filename: str
    page_number: int | None


@dataclass(frozen=True)
class Answer:
    answer: str
    citations: list[Citation]
    abstained: bool


ABSTENTION = "I don't have enough information to answer that question."
