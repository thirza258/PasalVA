"""CRAG-style retrieval evaluator built on a multilingual cross-encoder.

Two things were wrong before:

* ``upper_threshold``/``lower_threshold`` both defaulted to ``0.0``. Scores are
  sigmoid-normalised into ``(0, 1)``, so *every* document scored above the upper
  threshold and the verdict was unconditionally ``"correct"`` — the corrective
  branch of Corrective RAG was dead code.
* ``evaluate()`` returned a 4-tuple when ``docs`` was empty and a bare string
  otherwise. The caller compared the result against ``"correct"``, so the empty
  case fell through both branches and raised ``UnboundLocalError``.

``evaluate()`` now always returns an :class:`Evaluation`.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, List, Optional, Sequence

from common.text import split_sentences
from core.config import get_settings
from services.rag_service import RetrievalResult

logger = logging.getLogger(__name__)

CORRECT = "correct"
AMBIGUOUS = "ambiguous"
INCORRECT = "incorrect"


def _sigmoid(x: float) -> float:
    # math.exp overflows for large negative logits; clamp first.
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-min(x, 60.0)))
    e = math.exp(max(x, -60.0))
    return e / (1.0 + e)


@dataclass
class Evaluation:
    """Verdict plus the documents that survived it."""

    decision: str
    results: List[RetrievalResult] = field(default_factory=list)
    scores: List[float] = field(default_factory=list)
    best_score: float = 0.0

    @property
    def documents(self) -> List[str]:
        return [r.document for r in self.results]

    @property
    def metadatas(self) -> List[dict]:
        return [r.metadata for r in self.results]


class EvaluatorService:
    def __init__(self, model: Any = None, model_name: Optional[str] = None):
        settings = get_settings()
        self.settings = settings
        self.model_name = model_name or settings.RERANKER_MODEL
        self.max_length = settings.RERANKER_MAX_LENGTH
        self.upper_threshold = settings.upper_threshold
        self.lower_threshold = settings.lower_threshold
        self.strip_threshold = settings.strip_threshold
        self._model = model

    @property
    def model(self) -> Any:
        """Load the cross-encoder on first use, not at import time."""
        if self._model is None:
            import torch
            from sentence_transformers import CrossEncoder

            device = "cuda" if torch.cuda.is_available() else "cpu"
            logger.info("loading reranker '%s' on %s", self.model_name, device)
            self._model = CrossEncoder(
                self.model_name, max_length=self.max_length, device=device
            )
        return self._model

    # -- scoring ------------------------------------------------------------

    def score_docs(self, query: str, docs: Sequence[str]) -> List[float]:
        """Relevance in ``[0, 1]``, higher is better."""
        if not docs:
            return []

        raw = self.model.predict([[query, doc] for doc in docs])
        try:
            raw = raw.tolist()
        except AttributeError:
            raw = list(raw)

        # sentence-transformers applies a sigmoid for some checkpoints and
        # returns raw logits for others, so normalise only when we see values
        # outside the unit interval.
        if any(v < 0.0 or v > 1.0 for v in raw):
            return [_sigmoid(float(v)) for v in raw]
        return [float(v) for v in raw]

    def rerank(
        self, query: str, results: Sequence[RetrievalResult], top_k: Optional[int] = None
    ) -> List[RetrievalResult]:
        """Re-order candidates by cross-encoder relevance."""
        if not results:
            return []

        scores = self.score_docs(query, [r.document for r in results])
        for result, score in zip(results, scores):
            result.metadata.setdefault("pre_rerank_score", float(result.score))
            result.metadata["reranker_score"] = float(score)
            result.score = score
            result.source = f"{result.source}+rerank" if result.source else "rerank"

        ordered = sorted(results, key=lambda r: r.score, reverse=True)
        return ordered[: top_k or self.settings.TOP_K]

    # -- CRAG verdict -------------------------------------------------------

    def evaluate(
        self, query: str, results: Sequence[RetrievalResult], top_k: Optional[int] = None
    ) -> Evaluation:
        if not results:
            return Evaluation(decision=INCORRECT, results=[], scores=[], best_score=0.0)

        scores = self.score_docs(query, [r.document for r in results])
        for result, score in zip(results, scores):
            result.score = score

        best = max(scores)

        if best >= self.upper_threshold:
            decision = CORRECT
        elif best >= self.lower_threshold:
            decision = AMBIGUOUS
        else:
            decision = INCORRECT

        # Keep anything at or above the lower band; drop outright noise.
        kept = [
            r
            for r, s in sorted(
                zip(results, scores), key=lambda pair: pair[1], reverse=True
            )
            if s >= self.lower_threshold
        ][: top_k or self.settings.TOP_K]

        logger.info(
            "evaluator: decision=%s best=%.3f kept=%d/%d",
            decision,
            best,
            len(kept),
            len(results),
        )
        return Evaluation(
            decision=decision, results=kept, scores=sorted(scores, reverse=True), best_score=best
        )

    # -- CRAG knowledge refinement -----------------------------------------

    def refine_results(
        self, query: str, results: Sequence[RetrievalResult]
    ) -> List[RetrievalResult]:
        """Sentence-level refinement that keeps each chunk's provenance.

        Refining the concatenated context instead would strip the per-source
        citation headers, leaving the model unable to attribute anything.
        """
        refined: List[RetrievalResult] = []
        for result in results:
            text = self.knowledge_refinement(query, [result.document])
            if not text:
                continue
            refined.append(
                RetrievalResult(
                    document=text,
                    metadata=result.metadata,
                    score=result.score,
                    source=result.source,
                )
            )
        return refined or list(results)

    def knowledge_refinement(self, query: str, docs: Sequence[str]) -> str:
        """Strip irrelevant sentences from retrieved docs (CRAG §3.2).

        The threshold comparison was commented out, so this used to recompose
        every strip verbatim — an expensive no-op.
        """
        strips: List[str] = []
        for doc in docs:
            strips.extend(split_sentences(doc))

        strips = [s for s in strips if len(s.split()) >= 3]
        if not strips:
            return ""

        scores = self.score_docs(query, strips)
        relevant = [s for s, score in zip(strips, scores) if score >= self.strip_threshold]

        if not relevant:
            # Never return nothing: fall back to the three best strips.
            top = sorted(zip(strips, scores), key=lambda pair: pair[1], reverse=True)[:3]
            relevant = [s for s, _ in top]

        return " ".join(relevant)
