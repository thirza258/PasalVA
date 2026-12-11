"""End-to-end query orchestration: retrieve → evaluate → (correct) → generate.

Faults this replaces:

* ``response`` could be referenced before assignment. If ``decision`` came back
  as anything other than the exact strings the two ``if`` blocks tested for,
  neither branch ran and the return statement raised ``UnboundLocalError``. The
  evaluator's own inconsistent return type made that reachable.
* ``_ensure_populated`` ran once per query *and* once per extracted keyword.
  Because the collection could never actually be written to, the count stayed 0
  and every one of those calls re-fetched the whole Pasal API behind a 0.5s
  throttle — six or more sequential network round-trips per question.
* Retrieved documents and their metadata travelled as two parallel lists that
  were filtered independently.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from services.evaluator_service import (
    AMBIGUOUS,
    CORRECT,
    INCORRECT,
    EvaluatorService,
)
from services.llm_service import NO_ANSWER, LLMService, format_context
from services.pasal_service import PasalAPIError, PasalService
from services.pipeline_service import HybridRAGPipeline
from services.rag_service import RetrievalResult

logger = logging.getLogger(__name__)


@dataclass
class QueryResult:
    answer: str
    source_documents: List[str] = field(default_factory=list)
    sources: List[Dict[str, Any]] = field(default_factory=list)
    decision: str = INCORRECT
    keywords: List[str] = field(default_factory=list)
    elapsed_ms: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "answer": self.answer,
            "source_documents": self.source_documents,
            "sources": self.sources,
            "decision": self.decision,
            "keywords": self.keywords,
            "elapsed_ms": self.elapsed_ms,
        }


class AppPipeline:
    def __init__(
        self,
        retrieval: Optional[HybridRAGPipeline] = None,
        llm_service: Optional[LLMService] = None,
        evaluator_service: Optional[EvaluatorService] = None,
        pasal_service: Optional[PasalService] = None,
        speech_service: Optional[Any] = None,
        live_fallback: Optional[bool] = None,
    ):
        from core.config import get_settings

        settings = get_settings()
        self.settings = settings
        self.evaluator_service = evaluator_service or EvaluatorService()
        self.retrieval = retrieval or HybridRAGPipeline(evaluator=self.evaluator_service)
        self.llm_service = llm_service or LLMService()
        self.pasal_service = pasal_service if pasal_service is not None else PasalService()
        self._speech_service = speech_service
        self.live_fallback = (
            settings.PASAL_LIVE_FALLBACK if live_fallback is None else live_fallback
        )
        # Terms already fetched from the live API this process, so a repeated
        # question does not re-hit a throttled endpoint.
        self._fetched_terms: set[str] = set()
        self._fetched_terms_lock = threading.Lock()

    @property
    def speech_service(self) -> Any:
        if self._speech_service is None:
            from services.speech_service import SpeechService

            self._speech_service = SpeechService()
        return self._speech_service

    # -- main entry point ---------------------------------------------------

    def process_query(self, query: str) -> Dict[str, Any]:
        started = time.perf_counter()
        query = (query or "").strip()

        if not query:
            return QueryResult(
                answer="Silakan ajukan pertanyaan hukum Anda.", decision=INCORRECT
            ).to_dict()

        logger.info("processing query: %s", query)
        keywords = self.llm_service.get_keyword_from_query(query)
        logger.info("keywords: %s", keywords)

        results = self._retrieve(query, keywords)
        evaluation = self._evaluate(query, results)

        # CRAG correction: the corpus did not confidently answer, so top it up
        # from the live API and retry once.
        if evaluation.decision != CORRECT and self._should_try_live(query, keywords):
            fetched = self._populate_from_pasal(query, keywords)
            if fetched:
                logger.info("re-retrieving after ingesting %d live snippets", fetched)
                results = self._retrieve(query, keywords)
                evaluation = self._evaluate(query, results)

        if not evaluation.results:
            return QueryResult(
                answer=NO_ANSWER,
                decision=evaluation.decision,
                keywords=keywords,
                elapsed_ms=self._ms(started),
            ).to_dict()

        results = evaluation.results
        if evaluation.decision == AMBIGUOUS:
            # Weak evidence: strip the irrelevant sentences before generating,
            # keeping each chunk's citation intact.
            results = self._refine(query, results)
        context = format_context(results)

        answer = self.llm_service.generate_answer_with_context(query, context)

        return QueryResult(
            answer=answer,
            source_documents=[r.document for r in results],
            sources=[self._source_dict(r) for r in results],
            decision=evaluation.decision,
            keywords=keywords,
            elapsed_ms=self._ms(started),
        ).to_dict()

    # -- steps --------------------------------------------------------------

    def _retrieve(self, query: str, keywords: Sequence[str]) -> List[RetrievalResult]:
        try:
            # Reranking happens inside _evaluate, which scores with the same
            # cross-encoder; doing it twice would double the cost for nothing.
            return self.retrieval.retrieve(query, keywords=keywords, rerank=False)
        except Exception as exc:
            logger.error("retrieval failed: %s", exc, exc_info=True)
            return []

    def _evaluate(self, query: str, results: Sequence[RetrievalResult]):
        from services.evaluator_service import Evaluation

        try:
            return self.evaluator_service.evaluate(query, results)
        except Exception as exc:
            logger.error("evaluator failed: %s", exc, exc_info=True)
            # Degrade to "use what we retrieved" rather than discarding it.
            return Evaluation(
                decision=AMBIGUOUS if results else INCORRECT,
                results=list(results)[: self.settings.TOP_K],
            )

    def _refine(
        self, query: str, results: Sequence[RetrievalResult]
    ) -> List[RetrievalResult]:
        try:
            return self.evaluator_service.refine_results(query, results)
        except Exception as exc:
            logger.warning("knowledge refinement skipped: %s", exc)
            return list(results)

    @staticmethod
    def _source_dict(result: RetrievalResult) -> Dict[str, Any]:
        meta = result.metadata
        return {
            "title": meta.get("title"),
            "type": meta.get("type"),
            "number": meta.get("number"),
            "year": meta.get("year"),
            "status": meta.get("status"),
            "frbr_uri": meta.get("frbr_uri"),
            "citation": result.citation(),
            "score": round(float(result.score), 4),
            "retriever": result.source,
            "excerpt": result.document[:280],
        }

    @staticmethod
    def _ms(started: float) -> int:
        return int((time.perf_counter() - started) * 1000)

    # -- live corpus top-up -------------------------------------------------

    def _should_try_live(self, query: str, keywords: Sequence[str]) -> bool:
        if not self.live_fallback:
            return False
        if self.pasal_service is None or not self.pasal_service.is_configured():
            return False
        with self._fetched_terms_lock:
            return bool(set(self._search_terms(query, keywords)) - self._fetched_terms)

    @staticmethod
    def _search_terms(query: str, keywords: Optional[Sequence[str]]) -> List[str]:
        terms = [query.strip()]
        for kw in keywords or []:
            kw = str(kw).strip()
            if kw and kw.lower() not in {t.lower() for t in terms}:
                terms.append(kw)
        # Cap the fan-out: each term is a throttled network round-trip.
        return terms[:4]

    def _populate_from_pasal(
        self, query: str, keywords: Optional[Sequence[str]] = None
    ) -> int:
        """Fetch from pasal.id into the vector store. Returns snippets ingested."""
        if self.pasal_service is None or not self.pasal_service.is_configured():
            return 0

        ingested = 0
        for term in self._search_terms(query, keywords):
            with self._fetched_terms_lock:
                if term in self._fetched_terms:
                    continue
                # Bound the process-local cache so a long-running worker does
                # not retain every term it has ever seen.
                if len(self._fetched_terms) >= 1000:
                    self._fetched_terms.clear()
                self._fetched_terms.add(term)
            try:
                response = self.pasal_service.search_pasal(term)
                snippets, metadatas = self.pasal_service._get_snippets_and_metadata(
                    response
                )
                if not snippets:
                    continue
                written = self.retrieval.index_documents(snippets, metadatas)
                ingested += written
                logger.info("ingested %d snippets for term '%s'", written, term)
            except PasalAPIError as exc:
                logger.warning("pasal lookup failed for '%s': %s", term, exc)
            except Exception as exc:
                logger.error("ingest failed for '%s': %s", term, exc, exc_info=True)

        return ingested

    # -- health -------------------------------------------------------------

    def health(self) -> Dict[str, Any]:
        try:
            count = self.retrieval.document_count()
        except Exception as exc:
            return {"vector_store": "unreachable", "error": str(exc), "documents": 0}
        return {
            "vector_store": "ok" if count > 0 else "empty",
            "documents": count,
            "embedding_model": self.settings.DENSE_EMBEDDING_MODEL,
            "llm_model": self.settings.LLM_MODEL,
            "reranker_model": self.settings.RERANKER_MODEL,
            "pasal_api": "configured"
            if self.pasal_service and self.pasal_service.is_configured()
            else "disabled",
        }
