"""ChromaService: the write path that had never once executed."""

from __future__ import annotations

import pytest

from services.chroma_service import ChromaError, content_hash, sanitize_metadata


def test_insert_accepts_collection_name_kwarg(chroma_service):
    """Regression: every caller passed collection_name= and got a TypeError.

    The exception was swallowed by a bare `except`, so the vector store stayed
    silently empty for the life of the application.
    """
    written = chroma_service.insert_to_chroma(
        collection_name="test_collection",
        documents=["pasal satu", "pasal dua"],
        metadatas=[{"a": 1}, {"a": 2}],
        embeddings=[[1.0] * 8, [0.5] * 8],
    )

    assert written == 2
    assert chroma_service.get_collection_count() == 2


def test_insert_reaches_the_collection(chroma_service, fake_chroma_client):
    chroma_service.insert_to_chroma(
        documents=["dokumen"], embeddings=[[1.0] * 8]
    )
    assert fake_chroma_client.collections["test_collection"].upsert_calls == 1


def test_insert_rejects_a_mismatched_collection_name(chroma_service):
    with pytest.raises(ValueError, match="bound to collection"):
        chroma_service.insert_to_chroma(
            documents=["x"], embeddings=[[1.0] * 8], collection_name="other"
        )


def test_reingest_is_idempotent(chroma_service):
    docs = ["undang-undang perlindungan konsumen", "kitab undang-undang hukum pidana"]
    embeddings = [[1.0] * 8, [0.25] * 8]

    first = chroma_service.insert_to_chroma(documents=docs, embeddings=embeddings)
    second = chroma_service.insert_to_chroma(documents=docs, embeddings=embeddings)

    assert first == 2
    assert second == 0
    assert chroma_service.get_collection_count() == 2


def test_duplicate_ids_within_one_batch_are_collapsed(chroma_service):
    written = chroma_service.insert_to_chroma(
        documents=["sama", "sama", "beda"],
        embeddings=[[1.0] * 8, [1.0] * 8, [0.2] * 8],
    )
    assert written == 2


def test_sequential_populates_do_not_overwrite_each_other(chroma_service):
    """Regression: ids were f"chunk_{i}", restarting at 0 on every call.

    The second batch therefore overwrote the first batch's documents instead of
    adding to them.
    """
    chroma_service.insert_to_chroma(documents=["batch satu"], embeddings=[[1.0] * 8])
    chroma_service.insert_to_chroma(documents=["batch dua"], embeddings=[[0.1] * 8])

    assert chroma_service.get_collection_count() == 2


def test_dimension_mismatch_fails_loudly(chroma_service):
    """A 768-d vector must never land in a 1024-d collection unnoticed."""
    with pytest.raises(ChromaError, match="dimension"):
        chroma_service.insert_to_chroma(
            documents=["salah"], embeddings=[[1.0] * 4]
        )


def test_misaligned_embeddings_are_rejected(chroma_service):
    with pytest.raises(ChromaError, match="embedding count"):
        chroma_service.insert_to_chroma(
            documents=["satu", "dua"], embeddings=[[1.0] * 8]
        )


def test_misaligned_metadata_is_rejected(chroma_service):
    with pytest.raises(ChromaError, match="metadata count"):
        chroma_service.insert_to_chroma(
            documents=["satu", "dua"],
            metadatas=[{"a": 1}],
            embeddings=[[1.0] * 8, [1.0] * 8],
        )


def test_batching_writes_everything(chroma_service):
    docs = [f"dokumen nomor {i}" for i in range(50)]
    embeddings = [[float(i % 7) + 1.0] * 8 for i in range(50)]

    written = chroma_service.insert_to_chroma(
        documents=docs, embeddings=embeddings, batch_size=7
    )

    assert written == 50
    assert chroma_service.get_collection_count() == 50


def test_empty_input_is_a_no_op(chroma_service):
    assert chroma_service.insert_to_chroma(documents=[]) == 0


def test_doc_id_is_always_stamped_into_metadata(chroma_service):
    chroma_service.insert_to_chroma(documents=["teks"], embeddings=[[1.0] * 8])
    stored = chroma_service.get_all()
    assert stored["metadatas"][0]["doc_id"] == content_hash("teks")


def test_count_survives_a_broken_backend(chroma_service, monkeypatch):
    monkeypatch.setattr(
        chroma_service.collection,
        "count",
        lambda: (_ for _ in ()).throw(ConnectionError("down")),
    )
    assert chroma_service.get_collection_count() == 0


def test_heartbeat_reports_reachability(chroma_service, fake_chroma_client):
    assert chroma_service.heartbeat() is True
    fake_chroma_client.heartbeat_ok = False
    assert chroma_service.heartbeat() is False


class TestSanitizeMetadata:
    def test_none_becomes_empty(self):
        assert sanitize_metadata(None) == {}

    def test_null_values_are_dropped(self):
        assert sanitize_metadata({"a": None, "b": 1}) == {"b": 1}

    def test_scalars_pass_through(self):
        meta = {"s": "x", "i": 1, "f": 1.5, "b": True}
        assert sanitize_metadata(meta) == meta

    def test_sequences_are_flattened(self):
        assert sanitize_metadata({"tags": ["a", "b"]}) == {"tags": "a, b"}

    def test_nested_dicts_are_stringified(self):
        """Chroma rejects nested metadata; the Pasal API returns it."""
        out = sanitize_metadata({"work": {"title": "UU"}})
        assert isinstance(out["work"], str)


def test_content_hash_is_stable_and_distinct():
    assert content_hash("teks") == content_hash("teks")
    assert content_hash("teks") != content_hash("teks lain")
