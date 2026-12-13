import pytest

from scripts.evaluate_retrieval import (
    mean_reciprocal_rank,
    ranked_documents,
    recall_at_k,
    reciprocal_rank_at_k,
    unauthorized_count,
)
from scripts.evaluation_data import ALLOWED_DOCUMENTS, DOCUMENTS, QUESTIONS, USERS


def test_recall_and_reciprocal_rank_use_only_top_five_chunks():
    ids = ["a", "a", "b", "c", "c", "target"]
    assert ranked_documents(ids) == ["a", "b", "c"]
    assert recall_at_k(ids, {"b", "target"}) == 0.5
    assert reciprocal_rank_at_k(ids, {"b"}) == 0.5
    assert reciprocal_rank_at_k(ids, {"target"}) == 0
    assert recall_at_k(ids, {"target"}) == 0
    assert recall_at_k(ids, set()) == 0
    assert mean_reciprocal_rank([1, 0.5, 0]) == pytest.approx(0.5)
    assert mean_reciprocal_rank([]) == 0


def test_leakage_counts_chunks_not_deduplicated_documents():
    assert (
        unauthorized_count(["ok", "bad", "bad", "ok", "ok", "bad"], frozenset({"ok"}))
        == 2
    )


def test_fixture_labels_are_consistent():
    document_ids = {doc[0] for doc in DOCUMENTS}
    assert len(QUESTIONS) == 13
    for _, _, user, relevant in QUESTIONS:
        assert user in USERS
        assert relevant <= ALLOWED_DOCUMENTS[user] <= document_ids
