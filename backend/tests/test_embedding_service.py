"""EmbeddingService: alignment and dimension guarantees."""

from __future__ import annotations

import pytest

from services.embedding_service import EmbeddingError, EmbeddingService
from tests.fakes import FakeOllamaEmbedClient


def test_embeds_every_document(embedding_service):
    vectors = embedding_service.embed_documents(["satu", "dua", "tiga"])
    assert len(vectors) == 3
    assert all(len(v) == 8 for v in vectors)


def test_batches_cover_the_whole_input(embedding_service):
    """EMBEDDING_BATCH_SIZE is 4 in tests; 10 docs must still yield 10 vectors."""
    vectors = embedding_service.embed_documents([f"dokumen {i}" for i in range(10)])
    assert len(vectors) == 10
    assert len(embedding_service.client.calls) == 3


def test_a_failed_batch_raises_instead_of_silently_shortening(embedding_service):
    """Regression: batch failures were caught and skipped with `continue`, so
    the caller received fewer vectors than documents and every downstream id,
    document and metadata list silently misaligned."""
    embedding_service.client.fail_on = "beracun"

    with pytest.raises(RuntimeError):
        embedding_service.embed_documents(["aman", "beracun", "aman lagi"])


def test_dimension_drift_is_rejected():
    service = EmbeddingService(client=FakeOllamaEmbedClient(dim=16), model="test-embed")
    service.expected_dim = 8

    with pytest.raises(EmbeddingError, match="EMBEDDING_DIM"):
        service.embed_documents(["teks"])


def test_empty_response_raises(embedding_service, monkeypatch):
    monkeypatch.setattr(
        embedding_service.client, "embed", lambda **_: {"embeddings": []}
    )
    with pytest.raises(EmbeddingError, match="no embeddings"):
        embedding_service.embed_documents(["teks"])


def test_query_embedding_is_a_single_vector(embedding_service):
    vector = embedding_service.embed_query("apa itu hak konsumen")
    assert len(vector) == 8
    assert all(isinstance(v, float) for v in vector)


def test_empty_query_is_rejected(embedding_service):
    with pytest.raises(EmbeddingError, match="empty query"):
        embedding_service.embed_query("   ")


def test_empty_document_list_is_a_no_op(embedding_service):
    assert embedding_service.embed_documents([]) == []


def test_newlines_are_normalised(embedding_service):
    embedding_service.embed_documents(["baris\nsatu"])
    assert "\n" not in embedding_service.client.calls[0][0]


def test_prefixes_are_applied_when_configured(embedding_service):
    embedding_service.query_prefix = "query: "
    embedding_service.document_prefix = "passage: "

    embedding_service.embed_query("halo")
    embedding_service.embed_documents(["dunia"])

    assert embedding_service.client.calls[0][0] == "query: halo"
    assert embedding_service.client.calls[1][0] == "passage: dunia"


def test_object_style_ollama_response_is_supported(embedding_service, monkeypatch):
    """ollama-python returns an object in new versions, a dict in older ones."""

    class ObjectResponse:
        embeddings = [[1.0] * 8]

    monkeypatch.setattr(embedding_service, "_client", None)
    monkeypatch.setattr(
        EmbeddingService, "client", property(lambda self: _Client())
    )

    class _Client:
        def embed(self, model, input):
            return ObjectResponse()

    assert embedding_service.embed_query("halo") == [1.0] * 8
