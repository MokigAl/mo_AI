import math

import main


def test_cosine_similarity_ranks_related_vectors():
    assert math.isclose(main.cosine_similarity([1.0, 0.0], [1.0, 0.0]), 1.0)
    assert math.isclose(main.cosine_similarity([1.0, 0.0], [0.0, 1.0]), 0.0)
    assert main.cosine_similarity([1.0, 0.0], [-1.0, 0.0]) < 0


def test_cosine_similarity_handles_dimension_mismatch_and_zero_vectors():
    assert main.cosine_similarity([1.0], [1.0, 2.0]) == 0.0
    assert main.cosine_similarity([0.0, 0.0], [1.0, 2.0]) == 0.0


def test_embedding_endpoint_is_opt_in(monkeypatch):
    monkeypatch.setattr(main, "DOCUMENT_EMBEDDING_BASE_URL", "")
    monkeypatch.setattr(main, "DOCUMENT_EMBEDDING_MODEL", "")
    assert main.document_embedding_ready() is False
