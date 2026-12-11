"""Hybrid retrieval: dense + BM25, fused with RRF, then cross-encoder reranked.

This module used to be dead code — ``app_pipeline`` imported only
``DenseRAGService`` and the hybrid class was commented out. It also crashed on
use: ``meta['document']`` raised ``KeyError`` for any chunk whose metadata did
not carry a copy of its own text, which is every chunk the seed script writes.

Results are now carried as :class:`RetrievalResult` objects, so a document and
its metadata cannot come apart.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Sequence

from core.config import get_settings
from services.evaluator_service import EvaluatorService
from services.rag_service import DenseRAGService, RetrievalResult, SparseRAGService

logger = logging.getLogger(__name__)

# Distinguishes "caller did not supply a retriever" from "caller explicitly
# disabled it by passing None".
_UNSET = object()


def reciprocal_rank_fusion(
    ranked_lists: Sequence[Sequence[RetrievalResult]],
    k: int = 60,
    weights: Optional[Sequence[float]] = None,
) -> List[RetrievalResult]:
    """Fuse ranked lists with RRF (Cormack et al., 2009).

    ``score(d) = Σ_lists w_l / (k + rank(d))`` where rank is 1-based. Equal
    weights reduce exactly to standard RRF. A document present in only one
    list keeps that list's contribution — it is not penalised, which is the
    property that makes RRF robust to one retriever returning nothing.
    """
    fused: Dict[str, RetrievalResult] = {}
    scores: Dict[str, float] = {}
    weight_list = list(weights or [1.0] * len(ranked_lists))
    if len(weight_list) != len(ranked_lists):
        raise ValueError("one fusion weight is required per ranked list")

    for ranked, weight in zip(ranked_lists, weight_list):
        for rank, result in enumerate(ranked, start=1):
            key = result.doc_id
            scores[key] = scores.get(key, 0.0) + float(weight) / (k + rank)
            if key not in fused:
                fused[key] = result
            elif result.source not in fused[key].source:
                # Remember that both retrievers agreed on this document.
                fused[key].source = f"{fused[key].source}+{result.source}"

    for key, result in fused.items():
        result.score = scores[key]

    return sorted(fused.values(), key=lambda r: r.score, reverse=True)


class HybridRAGPipeline:
    """Retrieve → fuse → rerank. Generation lives in :mod:`core.app_pipeline`."""

    def __init__(
        self,
        dense_service: Optional[DenseRAGService] = None,
        sparse_service: Any = _UNSET,
        evaluator: Optional[EvaluatorService] = None,
    ):
        settings = get_settings()
        self.settings = settings
        self.top_k = settings.TOP_K
        self.candidate_k = settings.CANDIDATE_K
        self.rrf_k = settings.RRF_K
        self.use_hybrid = settings.USE_HYBRID_RETRIEVAL
        self.fusion_mode = getattr(settings, "FUSION_MODE", "rrf")
        self.dense_candidate_k = getattr(
            settings, "RETRIEVAL_DENSE_CANDIDATES", self.candidate_k
        )
        self.sparse_candidate_k = getattr(
            settings, "RETRIEVAL_SPARSE_CANDIDATES", self.candidate_k
        )

        self.dense_rag_service = dense_service or DenseRAGService()
        if sparse_service is _UNSET:
            # Building the sparse retriever opens a second Chroma handle; skip
            # it entirely when hybrid retrieval is switched off.
            sparse_service = SparseRAGService() if self.use_hybrid else None
        self.sparse_rag_service = sparse_service
        self.evaluator = evaluator or EvaluatorService()

    # -- reads --------------------------------------------------------------

    def retrieve(
        self,
        query: str,
        keywords: Optional[Sequence[str]] = None,
        top_k: Optional[int] = None,
        rerank: bool = True,
        diagnostics: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievalResult]:
        """Candidate documents for a query, best first.

        A failure in either retriever degrades the result rather than
        destroying it — the other half still answers.
        """
        ranked_lists: List[List[RetrievalResult]] = []
        weights: List[float] = []
        channel_status: Dict[str, Dict[str, Any]] = {}
        fallbacks: List[Dict[str, Any]] = []

        try:
            dense = self.dense_rag_service.retrieve(query, k=self.dense_candidate_k)
            ranked_lists.append(dense)
            weights.append(float(getattr(self.settings, "RRF_DENSE_WEIGHT", 1.0)))
            channel_status["dense"] = {"status": "ok", "count": len(dense)}
            logger.info("dense retriever returned %d candidates", len(dense))
        except Exception as exc:
            channel_status["dense"] = {
                "status": "failed",
                "count": 0,
                "error": type(exc).__name__,
            }
            fallbacks.append(
                {
                    "channel": "dense",
                    "category": "retrieval_failure",
                    "message": str(exc)[:200],
                }
            )
            logger.error("dense retrieval failed: %s", exc, exc_info=True)

        if self.use_hybrid and self.sparse_rag_service is not None:
            try:
                sparse = self.sparse_rag_service.retrieve(
                    query, k=self.sparse_candidate_k, keywords=keywords
                )
                ranked_lists.append(sparse)
                weights.append(float(getattr(self.settings, "RRF_SPARSE_WEIGHT", 1.0)))
                channel_status["sparse"] = {"status": "ok", "count": len(sparse)}
                logger.info("sparse retriever returned %d candidates", len(sparse))
            except Exception as exc:
                channel_status["sparse"] = {
                    "status": "failed",
                    "count": 0,
                    "error": type(exc).__name__,
                }
                fallbacks.append(
                    {
                        "channel": "sparse",
                        "category": "retrieval_failure",
                        "message": str(exc)[:200],
                    }
                )
                logger.error("sparse retrieval failed: %s", exc, exc_info=True)
        else:
            channel_status["sparse"] = {"status": "disabled", "count": 0}

        diag: Dict[str, Any] = {
            "query": query,
            "channels": channel_status,
            "fusion_mode": self.fusion_mode,
            "fallbacks": fallbacks,
            "candidate_count": len({r.doc_id for lst in ranked_lists for r in lst}),
        }

        def emit() -> None:
            if diagnostics is not None:
                diagnostics.clear()
                diagnostics.update(diag)

        if not any(ranked_lists):
            diag["result"] = "empty_retrieval"
            emit()
            return []

        # Standard RRF remains the baseline; weighted fusion is opt-in.
        if self.fusion_mode == "weighted":
            fused = reciprocal_rank_fusion(ranked_lists, k=self.rrf_k, weights=weights)
        else:
            fused = reciprocal_rank_fusion(ranked_lists, k=self.rrf_k)

        if not rerank:
            diag["rerank"] = "skipped"
            emit()
            return fused[: top_k or self.top_k]

        try:
            result = self.evaluator.rerank(
                query, fused[: self.candidate_k], top_k=top_k or self.top_k
            )
            diag["rerank"] = "ok"
            diag["reranked_count"] = len(result)
            emit()
            return result
        except Exception as exc:
            logger.error("rerank failed, falling back to fused order: %s", exc)
            diag["rerank"] = "unavailable"
            diag["fallbacks"].append(
                {
                    "channel": "reranker",
                    "category": "reranker_failure",
                    "message": str(exc)[:200],
                }
            )
            emit()
            return fused[: top_k or self.top_k]

    def retrieve_with_diagnostics(
        self,
        query: str,
        keywords: Optional[Sequence[str]] = None,
        top_k: Optional[int] = None,
        rerank: bool = True,
    ) -> Dict[str, Any]:
        """Return results plus the channel/fusion diagnostics for this call."""
        diagnostics: Dict[str, Any] = {}
        results = self.retrieve(
            query,
            keywords=keywords,
            top_k=top_k,
            rerank=rerank,
            diagnostics=diagnostics,
        )
        diagnostics["results"] = [
            {
                "doc_id": r.doc_id,
                "citation": r.citation(),
                "channels": r.source,
                "score": round(float(r.score), 4),
            }
            for r in results
        ]
        return {"results": results, "diagnostics": diagnostics}

    # -- writes -------------------------------------------------------------

    def index_documents(
        self, documents: Sequence[str], metadatas: Optional[Sequence[Dict]] = None
    ) -> int:
        """Write to the dense store; the BM25 index rebuilds itself on demand."""
        written = self.dense_rag_service.index_documents(documents, metadatas)
        if self.sparse_rag_service is not None:
            self.sparse_rag_service._indexed_count = -1
        return written

    populate = index_documents

    @property
    def chroma_client(self):
        return self.dense_rag_service.chroma_client

    def document_count(self) -> int:
        return self.dense_rag_service.chroma_client.get_collection_count()
