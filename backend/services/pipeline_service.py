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
    ranked_lists: Sequence[Sequence[RetrievalResult]], k: int = 60
) -> List[RetrievalResult]:
    """Fuse ranked lists with RRF (Cormack et al., 2009).

    ``score(d) = Σ_lists 1 / (k + rank(d))`` where rank is 1-based. A document
    present in only one list keeps that list's contribution — it is not
    penalised, which is the property that makes RRF robust to one retriever
    returning nothing.
    """
    fused: Dict[str, RetrievalResult] = {}
    scores: Dict[str, float] = {}

    for ranked in ranked_lists:
        for rank, result in enumerate(ranked, start=1):
            key = result.doc_id
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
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
    ) -> List[RetrievalResult]:
        """Candidate documents for a query, best first.

        A failure in either retriever degrades the result rather than
        destroying it — the other half still answers.
        """
        ranked_lists: List[List[RetrievalResult]] = []

        try:
            dense = self.dense_rag_service.retrieve(query, k=self.candidate_k)
            ranked_lists.append(dense)
            logger.info("dense retriever returned %d candidates", len(dense))
        except Exception as exc:
            logger.error("dense retrieval failed: %s", exc, exc_info=True)

        if self.use_hybrid and self.sparse_rag_service is not None:
            try:
                sparse = self.sparse_rag_service.retrieve(
                    query, k=self.candidate_k, keywords=keywords
                )
                ranked_lists.append(sparse)
                logger.info("sparse retriever returned %d candidates", len(sparse))
            except Exception as exc:
                logger.error("sparse retrieval failed: %s", exc, exc_info=True)

        if not any(ranked_lists):
            return []

        fused = reciprocal_rank_fusion(ranked_lists, k=self.rrf_k)

        if not rerank:
            return fused[: top_k or self.top_k]

        try:
            return self.evaluator.rerank(query, fused[: self.candidate_k], top_k=top_k or self.top_k)
        except Exception as exc:
            logger.error("rerank failed, falling back to fused order: %s", exc)
            return fused[: top_k or self.top_k]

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
