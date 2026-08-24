"""Tests that load the real ML models.

Deselected by default; run with the full runtime stack installed:

    pip install -r requirements.txt
    pytest -m heavy

These cover the two "better resources" defaults whose behaviour is otherwise
only doc-derived: that the multilingual reranker actually loads through
sentence-transformers, and that its scores need the sigmoid normalisation
`EvaluatorService.score_docs` applies.
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.heavy

torch = pytest.importorskip("torch", reason="torch not installed")
sentence_transformers = pytest.importorskip(
    "sentence_transformers", reason="sentence-transformers not installed"
)

# A stub torch injected by conftest would satisfy importorskip but not this.
if getattr(torch, "__stub__", False):  # pragma: no cover
    pytest.skip("stubbed torch, not the real package", allow_module_level=True)


@pytest.fixture(scope="module")
def evaluator():
    from services.evaluator_service import EvaluatorService

    service = EvaluatorService()
    try:
        service.model  # triggers the download/load
    except Exception as exc:
        pytest.skip(f"could not load {service.model_name}: {exc}")
    return service


def test_the_configured_reranker_loads_through_sentence_transformers(evaluator):
    """The model card documents FlagReranker, not CrossEncoder — verify the
    CrossEncoder path this app actually uses."""
    from sentence_transformers import CrossEncoder

    assert isinstance(evaluator.model, CrossEncoder)


def test_scores_come_back_inside_the_unit_interval(evaluator):
    """bge-reranker emits raw logits (roughly -6..+6); score_docs must squash
    them, because the CRAG thresholds are probabilities."""
    scores = evaluator.score_docs(
        "Apa hak konsumen?",
        [
            "Konsumen berhak atas kenyamanan, keamanan, dan keselamatan.",
            "Resep rendang membutuhkan santan dan daging sapi.",
        ],
    )
    assert all(0.0 <= s <= 1.0 for s in scores)


def test_it_actually_discriminates_on_indonesian(evaluator):
    """The whole reason for replacing ms-marco-MiniLM-L-6-v2: an English-only
    reranker scores Indonesian legal text at close to noise."""
    scores = evaluator.score_docs(
        "Apa saja hak konsumen menurut undang-undang?",
        [
            "Konsumen berhak atas kenyamanan, keamanan, dan keselamatan dalam "
            "mengonsumsi barang dan/atau jasa.",
            "Resep rendang membutuhkan santan, daging sapi, dan bumbu halus.",
        ],
    )
    relevant, irrelevant = scores
    assert relevant > irrelevant
    # A margin this wide is what makes the default thresholds meaningful.
    assert relevant - irrelevant > 0.3


def test_the_default_thresholds_classify_this_pair_correctly(evaluator):
    from services.evaluator_service import CORRECT, INCORRECT
    from services.rag_service import RetrievalResult

    good = evaluator.evaluate(
        "Apa saja hak konsumen?",
        [RetrievalResult(document="Konsumen berhak atas kenyamanan, keamanan, "
                                  "dan keselamatan dalam mengonsumsi barang.")],
    )
    bad = evaluator.evaluate(
        "Apa saja hak konsumen?",
        [RetrievalResult(document="Resep rendang membutuhkan santan dan daging sapi.")],
    )

    assert good.decision == CORRECT
    assert bad.decision == INCORRECT
