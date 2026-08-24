"""Hybrid retrieval: RRF fusion over dense + sparse candidates."""

from __future__ import annotations

import pytest

from services.pipeline_service import HybridRAGPipeline, reciprocal_rank_fusion
from services.rag_service import RetrievalResult
from tests.conftest import SAMPLE_DOCS, SAMPLE_METAS


def make(doc: str, source: str = "dense"):
    return RetrievalResult(document=doc, metadata={"doc_id": doc}, source=source)


class TestReciprocalRankFusion:
    def test_formula_matches_the_paper(self):
        """score(d) = Σ 1/(k + rank), rank 1-based (Cormack et al. 2009)."""
        fused = reciprocal_rank_fusion([[make("a"), make("b")]], k=60)

        assert fused[0].score == pytest.approx(1 / 61)
        assert fused[1].score == pytest.approx(1 / 62)

    def test_agreement_between_retrievers_wins(self):
        dense = [make("a", "dense"), make("b", "dense")]
        sparse = [make("b", "sparse"), make("c", "sparse")]

        fused = reciprocal_rank_fusion([dense, sparse], k=60)

        # "b" is 2nd in one list and 1st in the other, so it outranks both
        # documents that appear only once.
        assert fused[0].document == "b"

    def test_a_document_in_only_one_list_is_not_penalised(self):
        fused = reciprocal_rank_fusion([[make("a")], [make("b", "sparse")]], k=60)
        assert {r.document for r in fused} == {"a", "b"}
        assert all(r.score == pytest.approx(1 / 61) for r in fused)

    def test_deduplicates_by_doc_id(self):
        fused = reciprocal_rank_fusion([[make("a")], [make("a", "sparse")]], k=60)
        assert len(fused) == 1

    def test_records_which_retrievers_agreed(self):
        fused = reciprocal_rank_fusion([[make("a", "dense")], [make("a", "sparse")]], k=60)
        assert "dense" in fused[0].source and "sparse" in fused[0].source

    def test_output_is_sorted_descending(self):
        fused = reciprocal_rank_fusion([[make("a"), make("b"), make("c")]], k=60)
        assert [r.score for r in fused] == sorted(
            [r.score for r in fused], reverse=True
        )

    def test_empty_input(self):
        assert reciprocal_rank_fusion([]) == []
        assert reciprocal_rank_fusion([[], []]) == []

    def test_smaller_k_sharpens_the_ranking(self):
        sharp = reciprocal_rank_fusion([[make("a"), make("b")]], k=1)
        flat = reciprocal_rank_fusion([[make("a"), make("b")]], k=1000)

        assert sharp[0].score - sharp[1].score > flat[0].score - flat[1].score


class TestHybridPipeline:
    def test_retrieves_from_both_halves(self, seeded_pipeline):
        results = seeded_pipeline.retrieve("konsumen", rerank=False)
        sources = " ".join(r.source for r in results)

        assert results
        assert "dense" in sources
        assert "sparse" in sources

    def test_metadata_survives_fusion(self, seeded_pipeline):
        """Regression: fusion looked up meta['document'], which raises KeyError
        for every chunk the seed script writes (it stores no metadata at all)."""
        for result in seeded_pipeline.retrieve("konsumen barang", rerank=False):
            assert "title" in result.metadata

    def test_no_keyerror_when_metadata_lacks_a_document_key(self, dense_service, evaluator):
        dense_service.index_documents(["teks tanpa metadata sama sekali"], [{}])
        pipeline = HybridRAGPipeline(
            dense_service=dense_service, sparse_service=None, evaluator=evaluator
        )
        assert pipeline.retrieve("teks", rerank=False)

    def test_a_dead_sparse_retriever_does_not_kill_the_query(
        self, seeded_pipeline, monkeypatch
    ):
        monkeypatch.setattr(
            seeded_pipeline.sparse_rag_service,
            "retrieve",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("bm25 down")),
        )
        assert seeded_pipeline.retrieve("konsumen", rerank=False)

    def test_a_dead_dense_retriever_does_not_kill_the_query(
        self, seeded_pipeline, monkeypatch
    ):
        monkeypatch.setattr(
            seeded_pipeline.dense_rag_service,
            "retrieve",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("chroma down")),
        )
        assert seeded_pipeline.retrieve("konsumen", rerank=False)

    def test_both_retrievers_dead_returns_empty(self, seeded_pipeline, monkeypatch):
        for service in (
            seeded_pipeline.dense_rag_service,
            seeded_pipeline.sparse_rag_service,
        ):
            monkeypatch.setattr(
                service,
                "retrieve",
                lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")),
            )
        assert seeded_pipeline.retrieve("konsumen") == []

    def test_reranking_is_applied_when_requested(self, seeded_pipeline):
        results = seeded_pipeline.retrieve("konsumen keamanan", rerank=True)
        assert results
        assert all("rerank" in r.source for r in results)

    def test_a_failing_reranker_falls_back_to_fused_order(
        self, seeded_pipeline, monkeypatch
    ):
        monkeypatch.setattr(
            seeded_pipeline.evaluator,
            "rerank",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("model missing")),
        )
        assert seeded_pipeline.retrieve("konsumen", rerank=True)

    def test_top_k_is_respected(self, seeded_pipeline):
        assert len(seeded_pipeline.retrieve("hukum orang", top_k=2, rerank=False)) <= 2

    def test_empty_corpus_returns_empty(self, hybrid_pipeline):
        assert hybrid_pipeline.retrieve("apa saja") == []

    def test_indexing_makes_documents_findable_by_both_halves(self, hybrid_pipeline):
        hybrid_pipeline.index_documents(SAMPLE_DOCS, SAMPLE_METAS)

        assert hybrid_pipeline.document_count() == len(SAMPLE_DOCS)
        assert hybrid_pipeline.dense_rag_service.retrieve("konsumen")
        assert hybrid_pipeline.sparse_rag_service.retrieve("konsumen")

    def test_hybrid_can_be_disabled(self, seeded_pipeline):
        seeded_pipeline.use_hybrid = False
        results = seeded_pipeline.retrieve("konsumen", rerank=False)
        assert all("sparse" not in r.source for r in results)
