import pytest

from app.core.exceptions import IngestionError
from app.core.models import Document, DocumentSegment
from app.ingestion import chunking
from app.ingestion.chunking import chunk_document, split_fixed, split_recursive


@pytest.mark.parametrize("splitter", [split_fixed, split_recursive])
def test_splitters_return_empty_list_for_empty_text(splitter) -> None:
    assert splitter("", 5) == []


@pytest.mark.parametrize("splitter", [split_fixed, split_recursive])
@pytest.mark.parametrize("text", ["tiny", "exact"])
def test_splitters_handle_text_smaller_than_or_equal_to_chunk_size(
    splitter, text: str
) -> None:
    assert splitter(text, len(text)) == [text]
    assert splitter(text, len(text) + 1) == [text]


def test_fixed_exact_multiples_and_shorter_final_chunk() -> None:
    assert split_fixed("abcdefghijkl", 4) == ["abcd", "efgh", "ijkl"]
    assert split_fixed("abcdefghij", 4) == ["abcd", "efgh", "ij"]


def test_fixed_zero_and_positive_overlap_windows() -> None:
    assert split_fixed("abcdefghij", 4) == ["abcd", "efgh", "ij"]
    assert split_fixed("abcdefghij", 4, 2) == ["abcd", "cdef", "efgh", "ghij"]


def test_fixed_overlap_one_less_than_chunk_size_and_no_trailing_window() -> None:
    assert split_fixed("abcde", 3, 2) == ["abc", "bcd", "cde"]
    assert split_fixed("abcd", 4, 3) == ["abcd"]


@pytest.mark.parametrize(
    ("chunk_size", "overlap"),
    [
        (0, 0),
        (-1, 0),
        (3, -1),
        (3, 3),
        (3, 4),
        (True, 0),
        (3, False),
        (3.0, 0),
        (3, 1.0),
    ],
)
@pytest.mark.parametrize("splitter", [split_fixed, split_recursive])
def test_splitters_reject_invalid_configuration(splitter, chunk_size, overlap) -> None:
    with pytest.raises(ValueError):
        splitter("text", chunk_size, overlap)


def test_recursive_prioritizes_paragraphs_and_preserves_separators() -> None:
    text = "first paragraph\n\nsecond paragraph"
    assert split_recursive(text, 17) == ["first paragraph\n\n", "second paragraph"]


def test_recursive_splits_by_newline_then_spaces() -> None:
    assert split_recursive("first\nsecond\nthird", 8) == [
        "first\n",
        "second\n",
        "third",
    ]
    assert split_recursive("one two three", 7) == ["one ", "two ", "three"]


def test_recursive_falls_back_to_character_slices_for_unbroken_text() -> None:
    assert split_recursive("abcdefghij", 4) == ["abcd", "efgh", "ij"]


def test_recursive_merges_small_pieces_and_reduces_overlap_when_needed() -> None:
    assert split_recursive("one two three", 8) == ["one two ", "three"]
    assert split_recursive("aaaa bbbb", 6, 4) == ["aaaa ", "a bbbb"]


@pytest.mark.parametrize("splitter", [split_fixed, split_recursive])
def test_splitters_enforce_maximum_size_and_are_lossless_without_overlap(
    splitter,
) -> None:
    text = "CafÃ©\n\n  preserves whitespace\tand Unicode âœ“"
    chunks = splitter(text, 9)
    assert all(len(chunk) <= 9 for chunk in chunks)
    assert "".join(chunks) == text


def test_recursive_overlap_is_used_when_it_fits() -> None:
    assert split_recursive("one two three four", 10, 3) == [
        "one two ",
        "wo three ",
        "ee four",
    ]


def test_chunk_document_segments_preserve_metadata_and_do_not_cross_boundaries() -> (
    None
):
    document = Document(filename="guide.pdf", text="stale", id="document")
    document.segments = [
        DocumentSegment("document", "alpha beta", 0, 2),
        DocumentSegment("document", "gamma delta", 1, 5),
    ]

    chunks = chunk_document(document, 5, strategy="fixed")

    assert [chunk.text for chunk in chunks] == ["alpha", " beta", "gamma", " delt", "a"]
    assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2, 3, 4]
    assert [(chunk.segment_index, chunk.page_number) for chunk in chunks] == [
        (0, 2),
        (0, 2),
        (1, 5),
        (1, 5),
        (1, 5),
    ]
    assert {chunk.document_id for chunk in chunks} == {document.id}
    assert len({chunk.id for chunk in chunks}) == len(chunks)


def test_chunk_document_without_segments_and_preserves_meaningful_whitespace() -> None:
    document = Document(filename="note.txt", text="  hello  ", id="document")

    chunks = chunk_document(document, 6)

    assert [chunk.text for chunk in chunks] == ["  hell", "o  "]
    assert [(chunk.segment_index, chunk.page_number) for chunk in chunks] == [
        (None, None),
        (None, None),
    ]


@pytest.mark.parametrize("segments", [[], [DocumentSegment("document", " \t\n", 0)]])
def test_chunk_document_rejects_blank_document_or_segments(segments) -> None:
    document = Document(
        filename="blank.txt", text=" \n", id="document", segments=segments
    )
    with pytest.raises(IngestionError, match="no meaningful chunks"):
        chunk_document(document, 5)


def test_chunk_document_rejects_inconsistent_segment_ownership() -> None:
    document = Document(filename="note.txt", text="text", id="document")
    document.segments = [DocumentSegment("other", "text", 0)]
    with pytest.raises(IngestionError, match="does not belong"):
        chunk_document(document, 5)


@pytest.mark.parametrize(
    "segments",
    [
        [
            DocumentSegment("document", "first", 1),
            DocumentSegment("document", "second", 1),
        ],
        [
            DocumentSegment("document", "first", 1),
            DocumentSegment("document", "second", 0),
        ],
    ],
)
def test_chunk_document_rejects_duplicate_or_out_of_order_indices(segments) -> None:
    document = Document(
        filename="note.txt", text="text", id="document", segments=segments
    )
    with pytest.raises(IngestionError, match="indices"):
        chunk_document(document, 5)


@pytest.mark.parametrize("strategy", ["unknown", "FIXED", None])
def test_chunk_document_rejects_unsupported_strategy(strategy) -> None:
    document = Document(filename="note.txt", text="text")
    with pytest.raises(ValueError, match="Unsupported"):
        chunk_document(document, 5, strategy=strategy)


def test_chunk_document_does_not_mutate_input() -> None:
    document = Document(filename="note.txt", text="original text", id="document")
    document.segments = [DocumentSegment("document", "first segment", 0, 1)]
    original_text = document.text
    original_segment = document.segments[0]

    chunk_document(document, 5, overlap=1, strategy="recursive")

    assert document.text == original_text
    assert document.segments == [original_segment]


@pytest.mark.parametrize(
    "text", ["", "abc", "abcdefghi", "a  b\n\nc", "\n\n\n   ", "é猫 \n猫", "aaaaaaa"]
)
@pytest.mark.parametrize("size", [1, 2, 3, 5])
def test_generated_splitter_invariants(text: str, size: int) -> None:
    for overlap in range(size):
        for splitter in (split_fixed, split_recursive):
            windows = splitter(text, size, overlap)
            assert windows == splitter(text, size, overlap)
            assert all(0 < len(window) <= size for window in windows)
            if overlap == 0:
                assert "".join(windows) == text
            if not text:
                assert windows == []
                continue
            # Track all possible covered offsets: repeated characters can make
            # the exact overlap ambiguous, so retain each valid interpretation.
            offsets = {len(windows[0])} if text.startswith(windows[0]) else set()
            for window in windows[1:]:
                offsets = {
                    end - shared + len(window)
                    for end in offsets
                    for shared in range(min(overlap, end, len(window) - 1) + 1)
                    if text[end - shared : end - shared + len(window)] == window
                }
            assert len(text) in offsets
        expected = []
        for start in range(0, len(text), size - overlap):
            expected.append(text[start : start + size])
            if start + size >= len(text):
                break
        assert split_fixed(text, size, overlap) == expected


@pytest.mark.parametrize("strategy", ["fixed", "recursive"])
def test_document_window_budget_exact_and_exceeded(monkeypatch, strategy: str) -> None:
    monkeypatch.setattr(chunking, "MAX_CHUNK_WINDOWS", 2)
    assert len(chunk_document(Document("a.txt", "abcd"), 2, strategy=strategy)) == 2
    with pytest.raises(IngestionError, match="window limit"):
        chunk_document(Document("a.txt", "abcde"), 2, strategy=strategy)


@pytest.mark.parametrize("strategy", ["fixed", "recursive"])
def test_document_character_budget_exact_and_exceeded(
    monkeypatch, strategy: str
) -> None:
    monkeypatch.setattr(chunking, "MAX_TOTAL_CHUNK_CHARACTERS", 4)
    assert len(chunk_document(Document("a.txt", "abcd"), 2, strategy=strategy)) == 2
    with pytest.raises(IngestionError, match="character limit"):
        chunk_document(Document("a.txt", "abcde"), 2, strategy=strategy)


@pytest.mark.parametrize("strategy", ["fixed", "recursive"])
@pytest.mark.parametrize("budget", ["MAX_CHUNK_WINDOWS", "MAX_TOTAL_CHUNK_CHARACTERS"])
def test_budgets_are_cumulative_across_segments_and_count_blank_windows(
    monkeypatch, strategy: str, budget: str
) -> None:
    document = Document(
        "a.txt",
        "stale",
        id="doc",
        segments=[DocumentSegment("doc", "  ", 0), DocumentSegment("doc", "ab", 1)],
    )
    monkeypatch.setattr(chunking, budget, 1 if budget == "MAX_CHUNK_WINDOWS" else 3)
    with pytest.raises(IngestionError, match="limit"):
        chunk_document(document, 2, strategy=strategy)


@pytest.mark.parametrize("strategy", ["fixed", "recursive"])
def test_high_overlap_rejected_by_budget(monkeypatch, strategy: str) -> None:
    monkeypatch.setattr(chunking, "MAX_TOTAL_CHUNK_CHARACTERS", 7)
    with pytest.raises(IngestionError, match="character limit"):
        chunk_document(Document("a.txt", "a b c d e"), 4, 3, strategy)


@pytest.mark.parametrize("strategy", ["fixed", "recursive"])
def test_stops_consuming_after_first_over_budget_window(
    monkeypatch, strategy: str
) -> None:
    consumed = []

    def windows(text, size, overlap):
        for index in range(10):
            consumed.append(index)
            yield "x"

    monkeypatch.setattr(
        chunking, "_iter_fixed" if strategy == "fixed" else "_iter_recursive", windows
    )
    monkeypatch.setattr(chunking, "MAX_CHUNK_WINDOWS", 2)
    with pytest.raises(IngestionError, match="window limit"):
        chunk_document(Document("a.txt", "text"), 2, strategy=strategy)
    assert consumed == [0, 1, 2]
