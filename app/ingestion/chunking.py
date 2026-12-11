"""Character-based chunking algorithms for extracted documents.

Low-level splitters preserve every input character.  The document-level API
omits whitespace-only windows because they are not meaningful retrieval units.
"""

from collections.abc import Generator, Iterable

from app.core.exceptions import IngestionError
from app.core.models import Chunk, Document

_SEPARATORS = ("\n\n", "\n", " ")
_STRATEGIES = {"fixed", "recursive"}


def _validate_configuration(chunk_size: int, overlap: int) -> None:
    """Validate a character chunking configuration."""
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int):
        raise ValueError("chunk_size must be an integer")  # noqa: TRY004
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")

    if isinstance(overlap, bool) or not isinstance(overlap, int):
        raise ValueError("overlap must be an integer")  # noqa: TRY004
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "overlap must be greater than or equal to zero and smaller than chunk_size"
        )


def split_fixed(text: str, chunk_size: int, overlap: int = 0) -> list[str]:
    """Split text into character windows, preserving text and whitespace exactly."""
    _validate_configuration(chunk_size, overlap)

    if not text:
        return []

    stride = chunk_size - overlap
    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = min(start + chunk_size, text_length)
        chunks.append(text[start:end])
        if end == text_length:
            break
        start += stride

    return chunks


def _pieces_with_separator(text: str, separator: str) -> Generator[str]:
    """Yield non-empty pieces with each separator attached to its predecessor."""
    start = 0
    while True:
        separator_index = text.find(separator, start)
        if separator_index == -1:
            if start < len(text):
                yield text[start:]
            return

        end = separator_index + len(separator)
        yield text[start:end]
        start = end


def _split_recursive_pieces(
    text: str,
    chunk_size: int,
    separator_position: int = 0,
) -> Generator[str]:
    """Yield fitting pieces using progressively less structured separators."""
    if not text:
        return
    if len(text) <= chunk_size:
        yield text
        return
    if separator_position >= len(_SEPARATORS):
        yield from (
            text[start : start + chunk_size]
            for start in range(0, len(text), chunk_size)
        )
        return

    separator = _SEPARATORS[separator_position]
    if separator not in text:
        yield from _split_recursive_pieces(text, chunk_size, separator_position + 1)
        return

    for piece in _pieces_with_separator(text, separator):
        yield from _split_recursive_pieces(
            text=piece, chunk_size=chunk_size, separator_position=separator_position + 1
        )


def _merge_pieces(pieces: Iterable[str], chunk_size: int, overlap: int) -> list[str]:
    """Greedily merge pieces; recursive overlap is a target, not a guarantee."""
    chunks = []
    current_pieces: list[str] = []
    current_length = 0

    for piece in pieces:
        if not piece:
            continue

        if current_length + len(piece) <= chunk_size:
            current_pieces.append(piece)
            current_length += len(piece)
            continue

        previous_chunk = "".join(current_pieces)
        if previous_chunk:
            chunks.append(previous_chunk)

        # Do not use [-0:], which returns the entire previous chunk in Python.
        actual_overlap = min(overlap, chunk_size - len(piece), len(previous_chunk))
        overlap_text = previous_chunk[-actual_overlap:] if actual_overlap else ""
        current_pieces = [overlap_text, piece] if overlap_text else [piece]
        current_length = len(overlap_text) + len(piece)

    if current_pieces:
        chunks.append("".join(current_pieces))

    return chunks


def split_recursive(text: str, chunk_size: int, overlap: int = 0) -> list[str]:
    """Split text recursively by paragraphs, lines, spaces, then characters.

    Requested overlap is reduced when required to fit the following piece, so
    recursive overlap is a target rather than an exact guarantee.
    """
    _validate_configuration(chunk_size, overlap)
    if not text:
        return []

    return _merge_pieces(_split_recursive_pieces(text, chunk_size), chunk_size, overlap)


def _validate_segments(document: Document) -> None:
    """Ensure document segments have matching owners and increasing indices."""
    previous_index = -1
    for segment in document.segments:
        if segment.document_id != document.id:
            raise IngestionError("Segment does not belong to document")
        if segment.segment_index <= previous_index:
            raise IngestionError(
                "Segment indices must be unique and in increasing order"
            )
        previous_index = segment.segment_index


def _source_units(document: Document) -> Iterable[tuple[str, int | None, int | None]]:
    """Yield authoritative segment text or unsegmented document text and metadata."""
    if document.segments:
        for segment in document.segments:
            yield segment.text, segment.segment_index, segment.page_number
        return
    yield document.text, None, None


def chunk_document(
    document: Document,
    chunk_size: int,
    overlap: int = 0,
    strategy: str = "fixed",
) -> list[Chunk]:
    """Chunk a document without crossing source-segment boundaries.

    Existing segments are authoritative.  Whitespace-only source units and
    windows are omitted here, unlike the low-level splitters that preserve all
    input characters.  The function does not preprocess or mutate its input.
    """
    _validate_configuration(chunk_size, overlap)
    if strategy not in _STRATEGIES:
        raise ValueError(f"Unsupported chunking strategy: {strategy!r}")
    _validate_segments(document)

    splitter = split_fixed if strategy == "fixed" else split_recursive
    chunks: list[Chunk] = []

    for text, segment_index, page_number in _source_units(document):
        if not text.strip():
            continue
        for chunk_text in splitter(text, chunk_size, overlap):
            if chunk_text.strip():
                chunks.append(
                    Chunk(
                        document_id=document.id,
                        text=chunk_text,
                        chunk_index=len(chunks),
                        segment_index=segment_index,
                        page_number=page_number,
                    )
                )

    if not chunks:
        raise IngestionError("Document produces no meaningful chunks")

    return chunks
