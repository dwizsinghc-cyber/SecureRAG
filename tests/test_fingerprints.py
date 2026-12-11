import copy
import re

import pytest

from app.core.exceptions import IngestionError
from app.core.models import Document, DocumentSegment
from app.ingestion.fingerprints import compute_content_hash, find_duplicate_ids


def document(text: str, doc_id: str = "one", **kwargs) -> Document:
    return Document(filename=doc_id + ".txt", text=text, id=doc_id, **kwargs)


def segmented(doc_id: str, *texts: str) -> Document:
    result = document("stale", doc_id)
    result.segments = [
        DocumentSegment(doc_id, text, i, i + 1) for i, text in enumerate(texts)
    ]
    return result


def test_hash_is_deterministic_and_identity_independent() -> None:
    first = document("Hello", "one")
    second = document("Hello", "two")
    digest = compute_content_hash(first)
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert digest == compute_content_hash(first) == compute_content_hash(second)
    assert first.id != second.id


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_normalizes_newlines_and_unicode(newline: str) -> None:
    assert compute_content_hash(
        document("Cafe\u0301" + newline + "text")
    ) == compute_content_hash(document("Café\ntext"))


@pytest.mark.parametrize("text", ["hello", "Hello!", " Hello", "Hello ", "Hello\n"])
def test_meaningful_differences_change_hash(text: str) -> None:
    assert compute_content_hash(document(text)) != compute_content_hash(
        document("Hello")
    )


def test_content_type_and_source_metadata_affect_hash() -> None:
    assert compute_content_hash(document("text")) != compute_content_hash(
        document("text", content_type="text/markdown")
    )
    first = segmented("one", "text")
    second = segmented("two", "text")
    second.segments[0].page_number = 2
    assert compute_content_hash(first) != compute_content_hash(second)
    second.segments[0].page_number = 1
    second.segments[0].segment_index = 2
    assert compute_content_hash(first) != compute_content_hash(second)


def test_segment_boundaries_and_representation_are_distinct() -> None:
    first = segmented("one", "a", "b\n\nc")
    second = segmented("two", "a\n\nb", "c")
    assert compute_content_hash(first) != compute_content_hash(second)
    assert compute_content_hash(segmented("one", "text")) != compute_content_hash(
        document("text")
    )


def test_segments_are_authoritative_and_input_unchanged() -> None:
    first = segmented("one", "Cafe\u0301\r\n", "next")
    second = segmented("two", "Café\n", "next")
    second.text = "different stale text"
    original = copy.deepcopy(first)
    assert compute_content_hash(first) == compute_content_hash(second)
    assert first == original


@pytest.mark.parametrize("text", ["", " \n\t"])
@pytest.mark.parametrize("has_segments", [False, True])
def test_rejects_empty_content(text: str, has_segments: bool) -> None:
    value = segmented("one", text) if has_segments else document(text)
    with pytest.raises(IngestionError):
        compute_content_hash(value)


@pytest.mark.parametrize("indices", [(0, 0), (1, 0)])
def test_rejects_duplicate_or_out_of_order_segments(indices: tuple[int, int]) -> None:
    value = segmented("one", "a", "b")
    for segment, index in zip(value.segments, indices):
        segment.segment_index = index
    with pytest.raises(IngestionError):
        compute_content_hash(value)


def test_rejects_wrong_segment_owner() -> None:
    value = segmented("one", "a")
    value.segments[0].document_id = "other"
    with pytest.raises(IngestionError):
        compute_content_hash(value)


def test_duplicate_matching_order_generators_and_identity() -> None:
    target = document("same", "target")
    first = document("same", "first")
    second = document("same", "second")
    candidates = [document("other", "other"), target, first, second, first]
    snapshot = copy.deepcopy(candidates)
    assert find_duplicate_ids(target, iter(candidates)) == ["first", "second"]
    assert candidates == snapshot
    assert target.id != first.id and target is not first
    assert find_duplicate_ids(target, []) == []
    assert find_duplicate_ids(target, [first]) == ["first"]


def test_malformed_candidate_is_not_suppressed_even_after_matching_id() -> None:
    target = document("same", "target")
    with pytest.raises(IngestionError):
        find_duplicate_ids(target, [document("same", "a"), document("", "a")])
