from pathlib import Path

import pymupdf
import pytest

from app.core.exceptions import IngestionError, UnsupportedFileTypeError
from app.core.permissions import UserContext, can_read_document
from app.ingestion import chunking, pipeline
from app.ingestion.fingerprints import compute_content_hash
from app.ingestion.pipeline import ingest_document


@pytest.mark.parametrize(
    ("extension", "content_type"), [("txt", "text/plain"), ("md", "text/markdown")]
)
@pytest.mark.parametrize("strategy", ["fixed", "recursive"])
def test_text_ingestion(
    tmp_path: Path, extension: str, content_type: str, strategy: str
) -> None:
    path = tmp_path / f"sample.{extension}"
    path.write_bytes("Cafe\u0301\r\nFirst line\rSecond line\nEnd".encode("utf-8"))
    owner = UserContext("alice", "tenant", frozenset({"staff"}))

    result = ingest_document(path, owner, chunk_size=10, overlap=2, strategy=strategy)

    assert result.document.text == "Café\nFirst line\nSecond line\nEnd"
    assert result.document.content_type == content_type
    assert result.content_hash == compute_content_hash(result.document)
    assert result.permissions.document_id == result.document.id
    assert (result.permissions.owner_id, result.permissions.tenant_id) == (
        "alice",
        "tenant",
    )
    assert (
        result.permissions.allowed_user_ids
        == result.permissions.allowed_roles
        == frozenset()
    )
    assert can_read_document(owner, result.document.id, result.permissions)
    assert not can_read_document(
        UserContext("bob", "tenant"), result.document.id, result.permissions
    )
    assert not can_read_document(
        UserContext("bob", "tenant", frozenset({"staff"})),
        result.document.id,
        result.permissions,
    )
    assert not can_read_document(
        UserContext("alice", "other"), result.document.id, result.permissions
    )
    assert [chunk.chunk_index for chunk in result.chunks] == list(
        range(len(result.chunks))
    )
    assert all(
        chunk.document_id == result.document.id
        and chunk.segment_index == 0
        and chunk.page_number is None
        and len(chunk.text) <= 10
        for chunk in result.chunks
    )


def test_pdf_pages_and_segments_are_preserved(tmp_path: Path) -> None:
    path = tmp_path / "sample.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "First page text")
        pdf.new_page()
        pdf.new_page().insert_text((72, 72), "Third page text")
        pdf.save(str(path))

    result = ingest_document(path, UserContext("alice", "tenant"), chunk_size=8)
    assert [
        (segment.segment_index, segment.page_number)
        for segment in result.document.segments
    ] == [(0, 1), (1, 3)]
    assert {(chunk.segment_index, chunk.page_number) for chunk in result.chunks} == {
        (0, 1),
        (1, 3),
    }
    assert all(
        segment.document_id == result.document.id
        for segment in result.document.segments
    )
    assert all(
        chunk.document_id == result.document.id and len(chunk.text) <= 8
        for chunk in result.chunks
    )
    assert [chunk.chunk_index for chunk in result.chunks] == list(
        range(len(result.chunks))
    )
    assert result.content_hash == compute_content_hash(result.document)


@pytest.mark.parametrize("user", [None, "alice", {}, object()])
def test_invalid_user_rejected_before_loading(monkeypatch, user) -> None:
    def fail_if_called(path):
        pytest.fail("loader must not be called")

    monkeypatch.setattr(pipeline, "load_document", fail_if_called)
    with pytest.raises(IngestionError, match="user context"):
        ingest_document("missing.txt", user, chunk_size=10)


@pytest.mark.parametrize(
    "kind", ["missing", "unsupported", "empty", "invalid", "invalid_pdf"]
)
def test_file_errors_propagate(tmp_path: Path, kind: str) -> None:
    path = (
        tmp_path
        / {
            "missing": "missing.txt",
            "unsupported": "test.csv",
            "empty": "empty.txt",
            "invalid": "invalid.txt",
            "invalid_pdf": "invalid.pdf",
        }[kind]
    )
    if kind != "missing":
        path.write_bytes(
            {
                "unsupported": b"text",
                "empty": b"",
                "invalid": b"\xff",
                "invalid_pdf": b"not a pdf",
            }[kind]
        )
    error = UnsupportedFileTypeError if kind == "unsupported" else IngestionError
    with pytest.raises(error):
        ingest_document(path, UserContext("alice", "tenant"), chunk_size=10)


@pytest.mark.parametrize(
    "config",
    [
        {"chunk_size": 0},
        {"chunk_size": 5, "overlap": 5},
        {"chunk_size": 5, "strategy": "unknown"},
        {"chunk_size": True},
    ],
)
def test_invalid_chunk_configuration_propagates(tmp_path: Path, config: dict) -> None:
    path = tmp_path / "sample.txt"
    path.write_text("example", encoding="utf-8")
    with pytest.raises(ValueError):
        ingest_document(path, UserContext("alice", "tenant"), **config)


def test_identical_content_keeps_independent_identities_and_policies(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sample.txt"
    path.write_text("same content", encoding="utf-8")
    alice, bob = UserContext("alice", "tenant"), UserContext("bob", "tenant")
    first = ingest_document(path, alice, chunk_size=10)
    second = ingest_document(path, bob, chunk_size=10)
    assert first.content_hash == second.content_hash
    assert first.document.id != second.document.id
    assert can_read_document(alice, first.document.id, first.permissions)
    assert can_read_document(bob, second.document.id, second.permissions)
    assert not can_read_document(alice, second.document.id, second.permissions)
    assert not can_read_document(bob, first.document.id, first.permissions)


@pytest.mark.parametrize(
    "stage",
    [
        "load_document",
        "preprocess_document",
        "compute_content_hash",
        "DocumentPermissions",
        "chunk_document",
    ],
)
def test_stage_errors_propagate_without_partial_result(
    tmp_path: Path, monkeypatch, stage: str
) -> None:
    path = tmp_path / "sample.txt"
    path.write_text("some content", encoding="utf-8")
    error = RuntimeError("stage failed")

    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(pipeline, stage, fail)
    with pytest.raises(RuntimeError) as caught:
        ingest_document(path, UserContext("alice", "tenant"), chunk_size=5)
    assert caught.value is error


def test_pipeline_stage_order(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "sample.txt"
    path.write_text("some content", encoding="utf-8")
    calls = []
    for name in (
        "load_document",
        "preprocess_document",
        "compute_content_hash",
        "DocumentPermissions",
        "chunk_document",
    ):
        original = getattr(pipeline, name)

        def record(*args, _name=name, _original=original, **kwargs):
            calls.append(_name)
            return _original(*args, **kwargs)

        monkeypatch.setattr(pipeline, name, record)
    ingest_document(path, UserContext("alice", "tenant"), chunk_size=5)
    assert calls == [
        "load_document",
        "preprocess_document",
        "compute_content_hash",
        "DocumentPermissions",
        "chunk_document",
    ]


@pytest.mark.parametrize("strategy", ["fixed", "recursive"])
def test_chunk_budget_error_propagates_from_real_pipeline(
    tmp_path: Path, monkeypatch, strategy: str
) -> None:
    path = tmp_path / "sample.txt"
    path.write_text("abcdefgh", encoding="utf-8")
    monkeypatch.setattr(chunking, "MAX_CHUNK_WINDOWS", 1)
    with pytest.raises(IngestionError, match="window limit"):
        ingest_document(
            path, UserContext("alice", "tenant"), chunk_size=2, strategy=strategy
        )
