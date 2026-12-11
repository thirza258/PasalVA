"""Dense (vector) and sparse (BM25) retrievers over the legal corpus.

Both retrievers return ``RetrievalResult`` objects rather than parallel lists,
because the previous ``(documents, metadatas)`` tuples drifted out of alignment
the moment any filtering happened.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from common.text import INDONESIAN_STOPWORDS, tokenize_for_bm25
from core.config import get_settings
from services.chroma_service import ChromaService, content_hash
from services.embedding_service import EmbeddingService

logger = logging.getLogger(__name__)


def _drop_blanks(
    documents: Sequence[str], metadatas: Optional[Sequence[Dict[str, Any]]]
) -> tuple[List[str], Optional[List[Dict[str, Any]]]]:
    """Filter empty documents and their metadata *together*.

    Filtering only the documents leaves the two lists a different length, which
    the vector store then rejects — a blank row in an otherwise fine CSV would
    fail the whole ingest.
    """
    if metadatas is None:
        return [d for d in documents if d and d.strip()], None

    pairs = [
        (d, m) for d, m in zip(documents, metadatas) if d and d.strip()
    ]
    if not pairs:
        return [], []
    kept_docs, kept_metas = zip(*pairs)
    return list(kept_docs), list(kept_metas)


@dataclass
class RetrievalResult:
    """One retrieved chunk, with its provenance kept attached to its text."""

    document: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    score: float = 0.0
    source: str = ""

    @property
    def doc_id(self) -> str:
        return str(self.metadata.get("doc_id") or content_hash(self.document))

    def citation(self) -> str:
        """Human-readable source line for the answer prompt.

        Reads like "UU Perlindungan Konsumen · UU 8/1999 · Pasal 4 · berlaku",
        which is what lets the model attribute a claim to a specific provision
        rather than to a vague document title.
        """
        meta = self.metadata
        bits: List[str] = []

        if meta.get("title"):
            bits.append(str(meta["title"]))

        kind, number, year = meta.get("type"), meta.get("number"), meta.get("year")
        # "-" is the conventional placeholder for an instrument with no number
        # (the UUD, for one); rendering it gives "UUD -/1945".
        if str(number).strip() in {"-", "", "None"}:
            number = None
        if kind and number and year:
            bits.append(f"{kind} {number}/{year}")
        elif kind and year:
            bits.append(f"{kind} {year}")
        elif kind:
            bits.append(str(kind))

        if meta.get("article"):
            bits.append(str(meta["article"]))
        if meta.get("status"):
            bits.append(str(meta["status"]))

        return " · ".join(bits) if bits else "sumber tidak diketahui"


class DenseRAGService:
    """Vector search against ChromaDB."""

    def __init__(
        self,
        chroma_client: Optional[ChromaService] = None,
        embedding_service: Optional[EmbeddingService] = None,
    ):
        settings = get_settings()
        self.settings = settings
        self.top_k = settings.TOP_K
        self.candidate_k = settings.CANDIDATE_K
        self.embeddings = embedding_service or EmbeddingService()
        self.chroma_client = chroma_client or ChromaService(
            collection_name=settings.DENSE_RAG_COLLECTION
        )

    # -- writes -------------------------------------------------------------

    def index_documents(
        self,
        documents: Sequence[str],
        metadatas: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> int:
        """Embed and store documents. Returns the number newly written."""
        documents, metadatas = _drop_blanks(documents, metadatas)
        if not documents:
            return 0

        vectors = self.embeddings.embed_documents(documents)
        return self.chroma_client.insert_to_chroma(
            documents=documents,
            metadatas=metadatas,
            embeddings=vectors,
            ids=[content_hash(d) for d in documents],
        )

    # ``populate`` is the name the ingest fallback path uses.
    populate = index_documents

    # -- reads --------------------------------------------------------------

    def retrieve(
        self,
        query: str,
        k: Optional[int] = None,
        where_filter: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievalResult]:
        count = self.chroma_client.get_collection_count()
        if count == 0:
            logger.warning(
                "dense collection '%s' is empty", self.chroma_client.collection_name
            )
            return []

        vector = self.embeddings.embed_query(query)
        n = min(k or self.candidate_k, count)

        raw = self.chroma_client.query(
            query_embeddings=[vector], n_results=n, where=where_filter
        )

        documents = (raw.get("documents") or [[]])[0]
        metadatas = (raw.get("metadatas") or [[]])[0] or [{}] * len(documents)
        distances = (raw.get("distances") or [[]])[0] or [None] * len(documents)

        results: List[RetrievalResult] = []
        for doc, meta, dist in zip(documents, metadatas, distances):
            # Chroma returns a distance (lower is better); flip it so every
            # retriever in this codebase reports "higher is better".
            score = 1.0 / (1.0 + float(dist)) if dist is not None else 0.0
            results.append(
                RetrievalResult(
                    document=doc,
                    metadata=dict(meta or {}),
                    score=score,
                    source="dense",
                )
            )
        return results


class SparseRAGService:
    """BM25 keyword search over the same corpus Chroma holds.

    Reads from the dense collection by default: keeping a second, separately
    populated collection meant the sparse side was permanently empty, since
    nothing ever wrote to it.
    """

    def __init__(
        self,
        chroma_client: Optional[ChromaService] = None,
        collection_name: Optional[str] = None,
    ):
        settings = get_settings()
        self.settings = settings
        self.top_k = settings.TOP_K
        self.candidate_k = settings.CANDIDATE_K
        self.chroma_client = chroma_client or ChromaService(
            collection_name=collection_name or settings.SPARSE_RAG_COLLECTION
        )

        self.bm25: Any = None
        self.documents: List[str] = []
        self.metadatas: List[Dict[str, Any]] = []
        self.tokenized_corpus: List[List[str]] = []
        self._indexed_count = -1

    def _tokenize(self, text: str) -> List[str]:
        """Index legal phrases whole and retain ordinary BM25 tokens.

        Standard splitting alone destroys ``Pasal 28 ayat (2)`` and ``jo.``;
        preserving those expressions is what makes exact statutory lookup work.
        """
        from services.legal_tokenizer import legal_tokenize

        legal_tokens = legal_tokenize(text, stopwords=INDONESIAN_STOPWORDS)
        general_tokens = tokenize_for_bm25(
            text, stopwords=INDONESIAN_STOPWORDS
        )
        # Order is stable and duplicates are removed; the phrase tokens come
        # first so they still contribute to BM25 as separate terms.
        seen: set[str] = set()
        merged: List[str] = []
        for token in legal_tokens + general_tokens:
            if token not in seen:
                seen.add(token)
                merged.append(token)
        return merged

    def _build(self, documents: Sequence[str], metadatas: Sequence[Dict]) -> None:
        from rank_bm25 import BM25Okapi  # lazy: keeps import cost off startup

        self.documents = list(documents)
        self.metadatas = [dict(m or {}) for m in metadatas]
        self.tokenized_corpus = [self._tokenize(d) for d in self.documents]
        # BM25Okapi divides by the corpus average length and blows up on an
        # all-empty corpus.
        self.bm25 = BM25Okapi(self.tokenized_corpus) if any(self.tokenized_corpus) else None

    def ensure_index(self, force: bool = False) -> bool:
        """(Re)build the BM25 index when the collection has changed.

        The old code set ``_index_loaded = True`` once and never refreshed, so
        documents ingested after the first query were invisible to BM25 for the
        life of the process.
        """
        count = self.chroma_client.get_collection_count()
        if count == 0:
            self.bm25, self.documents, self.metadatas = None, [], []
            self.tokenized_corpus = []
            self._indexed_count = 0
            return False

        if not force and count == self._indexed_count and self.bm25 is not None:
            return True

        logger.info("building BM25 index over %d chunks", count)
        payload = self.chroma_client.get_all()
        self._build(payload.get("documents") or [], payload.get("metadatas") or [])
        self._indexed_count = count
        return self.bm25 is not None

    def index_documents(
        self,
        documents: Sequence[str],
        metadatas: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> int:
        documents, metadatas = _drop_blanks(documents, metadatas)
        if not documents:
            return 0
        written = self.chroma_client.insert_to_chroma(
            documents=documents,
            metadatas=metadatas,
            ids=[content_hash(d) for d in documents],
        )
        self._indexed_count = -1  # force rebuild on next query
        return written

    def retrieve(
        self, query: str, k: Optional[int] = None, keywords: Optional[Sequence[str]] = None
    ) -> List[RetrievalResult]:
        if not self.ensure_index():
            return []

        import numpy as np

        query_tokens = self._tokenize(query)
        scores = np.asarray(self.bm25.get_scores(query_tokens), dtype=float)

        # Keywords reinforce the query rather than replacing it. The old
        # `search_term = keyword if keyword else query` discarded the question
        # entirely whenever keyword extraction produced anything.
        matchable = set(query_tokens)
        for keyword in keywords or []:
            tokens = self._tokenize(keyword)
            if tokens:
                matchable.update(tokens)
                scores = scores + np.asarray(
                    self.bm25.get_scores(tokens), dtype=float
                )

        n = min(k or self.candidate_k, len(self.documents))
        if n <= 0 or not matchable:
            return []

        # Keep only documents that actually contain a search term. Testing the
        # score's sign instead would be wrong: BM25's IDF term goes negative for
        # any word present in most of the corpus, so on a small collection every
        # genuine match scores below zero.
        order = [
            i
            for i in np.argsort(scores)[::-1]
            if matchable.intersection(self.tokenized_corpus[i])
        ][:n]

        return [
            RetrievalResult(
                document=self.documents[i],
                metadata=self.metadatas[i] if i < len(self.metadatas) else {},
                score=float(scores[i]),
                source="sparse",
            )
            for i in order
        ]

    def retrieve_with_keywords(
        self, query: str, keywords: Sequence[str], k: Optional[int] = None
    ) -> List[RetrievalResult]:
        return self.retrieve(query, k=k, keywords=keywords)
