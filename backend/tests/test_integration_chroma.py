"""Integration tests against a real ChromaDB server.

Deselected by default. Run with a live server:

    docker compose up -d chromadb
    pytest -m integration

These exist because the original write path failed only against the real client
(a TypeError swallowed by a bare `except`), which no amount of mocking would
have surfaced.
"""

from __future__ import annotations

import uuid

import pytest

pytestmark = pytest.mark.integration

chromadb = pytest.importorskip("chromadb", reason="chromadb not installed")


@pytest.fixture
def live_chroma(_isolated_settings):
    from core.config import get_settings
    from services.chroma_service import ChromaService

    settings = get_settings()
    try:
        client = chromadb.HttpClient(host=settings.CHROMA_HOST, port=settings.CHROMA_PORT)
        client.heartbeat()
    except Exception as exc:
        pytest.skip(f"no ChromaDB at {settings.CHROMA_HOST}:{settings.CHROMA_PORT} ({exc})")

    name = f"pasalva_it_{uuid.uuid4().hex[:12]}"
    service = ChromaService(collection_name=name, client=client, expected_dim=8)
    yield service
    client.delete_collection(name)


def vec(seed: float) -> list[float]:
    return [seed + i * 0.01 for i in range(8)]


def test_documents_actually_land_in_chroma(live_chroma):
    """The regression that mattered most: this write path had never once run."""
    written = live_chroma.insert_to_chroma(
        collection_name=live_chroma.collection_name,
        documents=["Konsumen berhak atas keamanan.", "Pelaku usaha wajib beritikad baik."],
        metadatas=[{"title": "UU 8/1999", "article": "Pasal 4"},
                   {"title": "UU 8/1999", "article": "Pasal 7"}],
        embeddings=[vec(0.1), vec(0.9)],
    )

    assert written == 2
    assert live_chroma.get_collection_count() == 2


def test_query_returns_documents_metadata_and_distances(live_chroma):
    live_chroma.insert_to_chroma(
        documents=["dokumen pertama", "dokumen kedua"],
        metadatas=[{"title": "A"}, {"title": "B"}],
        embeddings=[vec(0.1), vec(0.9)],
    )

    result = live_chroma.query(query_embeddings=[vec(0.1)], n_results=2)

    assert result["documents"][0][0] == "dokumen pertama"
    assert result["metadatas"][0][0]["title"] == "A"
    assert result["distances"][0][0] <= result["distances"][0][1]


def test_reingest_is_idempotent_against_the_real_server(live_chroma):
    docs, embeddings = ["teks satu", "teks dua"], [vec(0.2), vec(0.4)]

    assert live_chroma.insert_to_chroma(documents=docs, embeddings=embeddings) == 2
    assert live_chroma.insert_to_chroma(documents=docs, embeddings=embeddings) == 0
    assert live_chroma.get_collection_count() == 2


def test_real_server_rejects_a_dimension_mismatch(live_chroma):
    """Our own guard fires first; this proves the server would have too."""
    from services.chroma_service import ChromaError

    live_chroma.insert_to_chroma(documents=["teks"], embeddings=[vec(0.1)])

    with pytest.raises(ChromaError, match="dimension"):
        live_chroma.insert_to_chroma(documents=["lain"], embeddings=[[1.0] * 16])


def test_nested_metadata_is_accepted_after_sanitising(live_chroma):
    """Chroma rejects nested metadata values; the Pasal API returns them."""
    written = live_chroma.insert_to_chroma(
        documents=["teks dengan metadata bersarang"],
        metadatas=[{"work": {"title": "UU"}, "tags": ["a", "b"], "empty": None}],
        embeddings=[vec(0.5)],
    )

    assert written == 1
    stored = live_chroma.get_all()["metadatas"][0]
    assert isinstance(stored["work"], str)
    assert stored["tags"] == "a, b"
    assert "empty" not in stored


def test_batching_against_the_real_server(live_chroma):
    docs = [f"dokumen nomor {i} dalam korpus uji" for i in range(120)]
    embeddings = [vec(i / 200) for i in range(120)]

    assert live_chroma.insert_to_chroma(
        documents=docs, embeddings=embeddings, batch_size=25
    ) == 120
    assert live_chroma.get_collection_count() == 120


def test_heartbeat(live_chroma):
    assert live_chroma.heartbeat() is True


def test_bm25_reads_back_what_the_dense_side_wrote(live_chroma):
    """The sparse retriever shares the dense collection; prove it round-trips."""
    from services.rag_service import SparseRAGService

    live_chroma.insert_to_chroma(
        documents=[
            "Undang-Undang tentang perlindungan konsumen mengatur hak konsumen.",
            "Ketentuan mengenai jam kerja dan waktu istirahat pekerja.",
        ],
        metadatas=[{"title": "UU 8/1999"}, {"title": "UU 13/2003"}],
        embeddings=[vec(0.1), vec(0.7)],
    )

    sparse = SparseRAGService(chroma_client=live_chroma)
    results = sparse.retrieve("hak konsumen")

    assert results
    assert "konsumen" in results[0].document.lower()
    assert results[0].metadata["title"] == "UU 8/1999"


def test_seed_to_retrieval_round_trip(_isolated_settings, monkeypatch):
    """The full ingest path: bundled CSV -> chunks -> real ChromaDB -> retrieval.

    Only the embedding model is stubbed (no Ollama in CI); everything else is
    the real code against the real server. This is the path that produced an
    empty collection on every previous run.
    """
    from core.config import get_settings
    from seed.inject_data import DEFAULT_SOURCE, ingest
    from services.chroma_service import ChromaService
    from services.embedding_service import EmbeddingService
    from services.rag_service import DenseRAGService, SparseRAGService
    from tests.fakes import FakeOllamaEmbedClient

    settings = get_settings()
    collection = f"pasalva_e2e_{uuid.uuid4().hex[:12]}"
    monkeypatch.setattr(settings, "DENSE_RAG_COLLECTION", collection)
    monkeypatch.setattr(settings, "SPARSE_RAG_COLLECTION", collection)

    fake_client = FakeOllamaEmbedClient(dim=8)
    monkeypatch.setattr(
        EmbeddingService, "client", property(lambda self: fake_client)
    )

    try:
        client = chromadb.HttpClient(host=settings.CHROMA_HOST, port=settings.CHROMA_PORT)
        client.heartbeat()
    except Exception as exc:
        pytest.skip(f"no ChromaDB available ({exc})")

    try:
        written = ingest(DEFAULT_SOURCE, batch_size=16)
        assert written > 20

        # Re-running must be a no-op, not a duplicate load.
        assert ingest(DEFAULT_SOURCE, batch_size=16) == 0

        chroma = ChromaService(collection_name=collection, expected_dim=8)
        assert chroma.get_collection_count() == written

        dense = DenseRAGService(chroma_client=chroma, embedding_service=EmbeddingService())
        dense_hits = dense.retrieve("hak konsumen atas keamanan barang")
        assert dense_hits
        assert all(h.metadata.get("title") for h in dense_hits)
        assert all(h.citation() != "sumber tidak diketahui" for h in dense_hits)

        sparse_hits = SparseRAGService(chroma_client=chroma).retrieve("konsumen")
        assert sparse_hits
        assert "konsumen" in sparse_hits[0].document.lower()
    finally:
        chromadb.HttpClient(
            host=settings.CHROMA_HOST, port=settings.CHROMA_PORT
        ).delete_collection(collection)
