"""CRAG evaluator: verdicts, reranking and knowledge refinement."""

from __future__ import annotations

import pytest

from services.evaluator_service import (
    AMBIGUOUS,
    CORRECT,
    INCORRECT,
    Evaluation,
    EvaluatorService,
)
from services.rag_service import RetrievalResult
from tests.fakes import FakeCrossEncoder


def results(*documents: str):
    return [RetrievalResult(document=d, source="dense") for d in documents]


class TestVerdicts:
    def test_empty_input_returns_an_evaluation_not_a_tuple(self, evaluator):
        """Regression: evaluate() returned a 4-tuple for empty docs and a bare
        string otherwise. The caller compared against "correct", so the empty
        case matched neither branch and raised UnboundLocalError."""
        evaluation = evaluator.evaluate("apa saja", [])

        assert isinstance(evaluation, Evaluation)
        assert evaluation.decision == INCORRECT
        assert evaluation.results == []

    def test_return_type_is_consistent_across_inputs(self, evaluator):
        empty = evaluator.evaluate("q", [])
        populated = evaluator.evaluate("q", results("dokumen"))
        assert type(empty) is type(populated)

    def test_a_strong_match_is_correct(self):
        evaluator = EvaluatorService(model=FakeCrossEncoder(scores={"dokumen": 0.9}))
        assert evaluator.evaluate("q", results("dokumen")).decision == CORRECT

    def test_a_middling_match_is_ambiguous(self):
        evaluator = EvaluatorService(model=FakeCrossEncoder(scores={"dokumen": 0.35}))
        assert evaluator.evaluate("q", results("dokumen")).decision == AMBIGUOUS

    def test_a_weak_match_is_incorrect(self):
        evaluator = EvaluatorService(model=FakeCrossEncoder(scores={"dokumen": 0.05}))
        assert evaluator.evaluate("q", results("dokumen")).decision == INCORRECT

    def test_thresholds_are_not_all_zero(self, evaluator):
        """Regression: upper/lower/strip all defaulted to 0.0, so every
        document scored "correct" and Corrective RAG never corrected."""
        assert evaluator.upper_threshold > evaluator.lower_threshold > 0

    def test_irrelevant_documents_are_dropped_from_the_result(self):
        evaluator = EvaluatorService(
            model=FakeCrossEncoder(scores={"bagus": 0.9, "sampah": 0.01})
        )
        evaluation = evaluator.evaluate("q", results("bagus", "sampah"))

        assert evaluation.documents == ["bagus"]

    def test_kept_documents_are_sorted_by_score(self):
        evaluator = EvaluatorService(
            model=FakeCrossEncoder(scores={"a": 0.6, "b": 0.9, "c": 0.7})
        )
        evaluation = evaluator.evaluate("q", results("a", "b", "c"))

        assert evaluation.documents == ["b", "c", "a"]

    def test_best_score_is_reported(self):
        evaluator = EvaluatorService(model=FakeCrossEncoder(scores={"a": 0.8}))
        assert evaluator.evaluate("q", results("a")).best_score == pytest.approx(0.8)

    def test_metadata_travels_with_the_verdict(self):
        evaluator = EvaluatorService(model=FakeCrossEncoder(scores={"a": 0.9}))
        result = RetrievalResult(document="a", metadata={"title": "UU"})
        evaluation = evaluator.evaluate("q", [result])

        assert evaluation.metadatas == [{"title": "UU"}]


class TestScoreNormalisation:
    def test_raw_logits_are_squashed_into_the_unit_interval(self):
        """sentence-transformers returns logits for some checkpoints and
        already-sigmoided scores for others."""
        evaluator = EvaluatorService(
            model=FakeCrossEncoder(scores={"a": 0.9, "b": 0.1}, raw_logits=True)
        )
        scores = evaluator.score_docs("q", ["a", "b"])

        assert all(0.0 <= s <= 1.0 for s in scores)
        assert scores[0] == pytest.approx(0.9, abs=1e-4)

    def test_unit_interval_scores_pass_through(self, evaluator):
        scores = evaluator.score_docs("konsumen hak", ["konsumen hak"])
        assert scores == [pytest.approx(1.0)]

    def test_extreme_logits_do_not_overflow(self):
        evaluator = EvaluatorService(model=FakeCrossEncoder(scores={"a": 1e-9}, raw_logits=True))
        scores = evaluator.score_docs("q", ["a"])
        assert 0.0 <= scores[0] <= 1.0

    def test_empty_document_list(self, evaluator):
        assert evaluator.score_docs("q", []) == []


class TestRerank:
    def test_reorders_by_relevance(self):
        evaluator = EvaluatorService(
            model=FakeCrossEncoder(scores={"a": 0.2, "b": 0.9, "c": 0.5})
        )
        ranked = evaluator.rerank("q", results("a", "b", "c"))

        assert [r.document for r in ranked] == ["b", "c", "a"]

    def test_respects_top_k(self):
        evaluator = EvaluatorService(model=FakeCrossEncoder())
        assert len(evaluator.rerank("q", results("a", "b", "c"), top_k=2)) == 2

    def test_records_that_reranking_happened(self):
        evaluator = EvaluatorService(model=FakeCrossEncoder())
        assert "rerank" in evaluator.rerank("q", results("a"))[0].source

    def test_empty_input(self, evaluator):
        assert evaluator.rerank("q", []) == []


class TestKnowledgeRefinement:
    def test_irrelevant_sentences_are_stripped(self):
        """Regression: the threshold comparison was commented out, so every
        strip was recomposed verbatim — an expensive no-op."""
        evaluator = EvaluatorService(
            model=FakeCrossEncoder(
                scores={
                    "Konsumen berhak atas keamanan produk.": 0.9,
                    "Cuaca hari ini sangat cerah sekali.": 0.01,
                }
            )
        )
        refined = evaluator.knowledge_refinement(
            "hak konsumen",
            ["Konsumen berhak atas keamanan produk. Cuaca hari ini sangat cerah sekali."],
        )

        assert "Konsumen berhak" in refined
        assert "Cuaca" not in refined

    def test_never_returns_empty_when_documents_exist(self):
        evaluator = EvaluatorService(model=FakeCrossEncoder(scores={}))
        refined = evaluator.knowledge_refinement(
            "zzz", ["Kalimat pertama di sini. Kalimat kedua di sini."]
        )
        assert refined

    def test_empty_documents(self, evaluator):
        assert evaluator.knowledge_refinement("q", []) == ""

    def test_very_short_fragments_are_ignored(self, evaluator):
        assert evaluator.knowledge_refinement("q", ["Ya. Ok."]) == ""

    def test_no_nltk_punkt_needed(self, evaluator):
        """Regression: sent_tokenize raised LookupError without punkt data."""
        assert evaluator.knowledge_refinement(
            "hak", ["Setiap orang berhak hidup. Itu ketentuan dasar negara."]
        )


def test_model_is_not_loaded_at_construction(monkeypatch):
    """Constructing the evaluator must not download a cross-encoder."""
    evaluator = EvaluatorService()
    assert evaluator._model is None
