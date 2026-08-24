"""End-to-end query orchestration with fakes for every external service."""

from __future__ import annotations

import pytest

from core.app_pipeline import AppPipeline
from services.evaluator_service import AMBIGUOUS, CORRECT, EvaluatorService
from services.llm_service import NO_ANSWER, LLMService
from tests.conftest import SAMPLE_DOCS, SAMPLE_METAS
from tests.fakes import FakeChatModel, FakeCrossEncoder, FakePasalService


@pytest.fixture
def seeded_app(app_pipeline):
    app_pipeline.retrieval.index_documents(SAMPLE_DOCS, SAMPLE_METAS)
    return app_pipeline


class TestHappyPath:
    def test_answers_from_the_corpus(self, seeded_app):
        result = seeded_app.process_query("Apa hak konsumen atas keamanan barang?")

        assert result["answer"] == "Jawaban uji."
        assert result["source_documents"]
        assert result["decision"] in {CORRECT, AMBIGUOUS}

    def test_response_shape_is_stable(self, seeded_app):
        result = seeded_app.process_query("hak konsumen")
        assert set(result) == {
            "answer",
            "source_documents",
            "sources",
            "decision",
            "keywords",
            "elapsed_ms",
        }

    def test_sources_carry_citations(self, seeded_app):
        sources = seeded_app.process_query("konsumen keamanan barang")["sources"]
        assert sources
        assert all(s["citation"] for s in sources)
        assert all("excerpt" in s for s in sources)

    def test_context_reaches_the_model(self, seeded_app):
        seeded_app.process_query("konsumen keamanan")
        prompt = seeded_app.llm_service.model.prompts[-1]
        assert "Konteks hukum" in prompt
        assert "Sumber:" in prompt

    def test_elapsed_time_is_recorded(self, seeded_app):
        assert seeded_app.process_query("hak konsumen")["elapsed_ms"] >= 0


class TestDegradedPaths:
    def test_no_unbound_local_when_the_evaluator_is_indecisive(self, seeded_app, monkeypatch):
        """Regression: if `decision` was neither "correct" nor in
        ("ambiguous", "incorrect"), both branches were skipped and the return
        statement raised UnboundLocalError."""
        from services.evaluator_service import Evaluation

        monkeypatch.setattr(
            seeded_app.evaluator_service,
            "evaluate",
            lambda q, r, **k: Evaluation(decision="something_unexpected", results=list(r)[:2]),
        )
        result = seeded_app.process_query("hak konsumen")
        assert isinstance(result["answer"], str)

    def test_empty_query_is_handled(self, app_pipeline):
        for value in ("", "   ", None):
            assert app_pipeline.process_query(value)["answer"]

    def test_empty_corpus_says_so_instead_of_crashing(self, app_pipeline):
        result = app_pipeline.process_query("apa itu hukum")
        assert result["answer"] == NO_ANSWER
        assert result["source_documents"] == []

    def test_a_broken_evaluator_still_answers(self, seeded_app, monkeypatch):
        monkeypatch.setattr(
            seeded_app.evaluator_service,
            "evaluate",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("cross-encoder missing")),
        )
        result = seeded_app.process_query("hak konsumen")
        assert result["answer"] == "Jawaban uji."

    def test_a_broken_retriever_does_not_raise(self, seeded_app, monkeypatch):
        monkeypatch.setattr(
            seeded_app.retrieval,
            "retrieve",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("chroma down")),
        )
        assert seeded_app.process_query("hak konsumen")["answer"] == NO_ANSWER

    def test_a_broken_llm_returns_a_message_not_an_exception(self, seeded_app):
        seeded_app.llm_service._model = FakeChatModel(fail=True)
        assert "Maaf" in seeded_app.process_query("hak konsumen")["answer"]

    def test_keyword_extraction_failure_falls_back_to_query_terms(self, seeded_app):
        seeded_app.llm_service._model = FakeChatModel(structured_fail=True)
        result = seeded_app.process_query("perlindungan konsumen barang")
        assert result["keywords"]


class TestLiveFallback:
    def test_skipped_when_no_api_key_is_configured(self, app_pipeline):
        app_pipeline.process_query("apa itu hukum")
        assert app_pipeline.pasal_service.queries == []

    def test_triggered_when_the_corpus_cannot_answer(self, app_pipeline):
        app_pipeline.pasal_service = FakePasalService(configured=True)
        result = app_pipeline.process_query("hak konsumen")

        assert app_pipeline.pasal_service.queries
        assert app_pipeline.retrieval.document_count() > 0
        assert result["source_documents"]

    def test_not_retriggered_for_the_same_terms(self, app_pipeline):
        """Regression: `_ensure_populated` ran once per query AND once per
        keyword, each behind a 0.5s throttle, on every single request."""
        app_pipeline.pasal_service = FakePasalService(configured=True)

        app_pipeline.process_query("hak konsumen")
        first = len(app_pipeline.pasal_service.queries)
        app_pipeline.process_query("hak konsumen")

        assert len(app_pipeline.pasal_service.queries) == first

    def test_search_terms_are_capped(self, app_pipeline):
        terms = app_pipeline._search_terms("q", ["a", "b", "c", "d", "e", "f"])
        assert len(terms) <= 4

    def test_duplicate_terms_are_collapsed(self, app_pipeline):
        assert app_pipeline._search_terms("konsumen", ["konsumen", "Konsumen"]) == [
            "konsumen"
        ]

    def test_api_failure_is_survivable(self, app_pipeline):
        app_pipeline.pasal_service = FakePasalService(configured=True, fail=True)
        assert app_pipeline.process_query("hak konsumen")["answer"] == NO_ANSWER

    def test_can_be_disabled(self, app_pipeline):
        app_pipeline.pasal_service = FakePasalService(configured=True)
        app_pipeline.live_fallback = False

        app_pipeline.process_query("hak konsumen")
        assert app_pipeline.pasal_service.queries == []

    def test_a_confident_corpus_answer_skips_the_api(self, seeded_app):
        seeded_app.pasal_service = FakePasalService(configured=True)
        seeded_app.evaluator_service._model = FakeCrossEncoder(
            scores={doc: 0.95 for doc in SAMPLE_DOCS}
        )
        seeded_app.process_query("konsumen keamanan")

        assert seeded_app.pasal_service.queries == []


class TestKnowledgeRefinement:
    def test_ambiguous_evidence_is_refined_before_generation(self, seeded_app, monkeypatch):
        seeded_app.evaluator_service._model = FakeCrossEncoder(
            scores={doc: 0.3 for doc in SAMPLE_DOCS}
        )
        called = []
        original = seeded_app.evaluator_service.refine_results
        monkeypatch.setattr(
            seeded_app.evaluator_service,
            "refine_results",
            lambda q, r: called.append(1) or original(q, r),
        )
        seeded_app.process_query("konsumen")
        assert called

    def test_confident_evidence_is_not_refined(self, seeded_app, monkeypatch):
        seeded_app.evaluator_service._model = FakeCrossEncoder(
            scores={doc: 0.95 for doc in SAMPLE_DOCS}
        )
        called = []
        monkeypatch.setattr(
            seeded_app.evaluator_service,
            "refine_results",
            lambda q, r: called.append(1) or list(r),
        )
        seeded_app.process_query("konsumen")
        assert not called


class TestHealth:
    def test_reports_an_empty_store(self, app_pipeline):
        assert app_pipeline.health()["vector_store"] == "empty"

    def test_reports_a_populated_store(self, seeded_app):
        health = seeded_app.health()
        assert health["vector_store"] == "ok"
        assert health["documents"] == len(SAMPLE_DOCS)

    def test_reports_configured_models(self, app_pipeline):
        health = app_pipeline.health()
        assert health["embedding_model"] and health["llm_model"]

    def test_reports_an_unreachable_store(self, app_pipeline, monkeypatch):
        monkeypatch.setattr(
            app_pipeline.retrieval,
            "document_count",
            lambda: (_ for _ in ()).throw(ConnectionError("down")),
        )
        assert app_pipeline.health()["vector_store"] == "unreachable"


def test_construction_loads_no_models():
    """Regression: building the pipeline downloaded Whisper, VITS and a
    cross-encoder, and shelled out to `ollama pull`."""
    pipeline = AppPipeline(
        retrieval=object(),
        llm_service=LLMService(model=FakeChatModel()),
        evaluator_service=EvaluatorService(model=FakeCrossEncoder()),
        pasal_service=FakePasalService(configured=False),
        speech_service=object(),
    )
    assert pipeline.llm_service._model is not None
