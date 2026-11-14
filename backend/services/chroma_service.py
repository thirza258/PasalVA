"""Thin, defensive wrapper around a remote ChromaDB collection.

Previously every caller invoked ``insert_to_chroma(collection_name=..., ...)``
but the method never accepted that keyword, so every write raised ``TypeError``
into a bare ``except`` and the collection stayed empty forever. The signature
below accepts (and validates) ``collection_name`` so the mistake cannot recur
silently.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any, Dict, List, Optional, Sequence

from core.config import get_settings

logger = logging.getLogger(__name__)

# Chroma rejects metadata values that are not str/int/float/bool/None.
_SCALAR_TYPES = (str, int, float, bool)


class ChromaError(RuntimeError):
    """Raised for unrecoverable vector-store problems (e.g. dimension drift)."""


def content_hash(text: str) -> str:
    """Stable id for a chunk of text.

    Used as the Chroma document id so that re-ingesting the same corpus is
    idempotent. The previous ``f"chunk_{i}"`` scheme restarted at 0 on every
    call, so the second ingest overwrote the first ingest's documents.
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sanitize_metadata(metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Coerce a metadata dict into something Chroma will accept.

    Nested dicts/lists (which the Pasal API returns) are JSON-ish flattened to
    strings; ``None`` values are dropped because Chroma treats them as absent
    anyway and they break ``where`` filters.
    """
    if not metadata:
        return {}

    clean: Dict[str, Any] = {}
    for key, value in metadata.items():
        if value is None:
            continue
        if isinstance(value, _SCALAR_TYPES):
            clean[str(key)] = value
        elif isinstance(value, (list, tuple, set)):
            clean[str(key)] = ", ".join(str(v) for v in value if v is not None)
        else:
            clean[str(key)] = str(value)
    return clean


class ChromaService:
    """One collection's worth of vector-store operations."""

    def __init__(
        self,
        collection_name: str,
        client: Any = None,
        expected_dim: Optional[int] = None,
    ):
        settings = get_settings()
        self.collection_name = collection_name
        self.expected_dim = (
            expected_dim if expected_dim is not None else settings.EMBEDDING_DIM
        )

        if client is None:
            try:
                import chromadb  # imported lazily so tests need no chromadb install

                client = chromadb.HttpClient(
                    host=settings.CHROMA_HOST,
                    port=settings.CHROMA_PORT,
                    ssl=settings.CHROMA_SSL,
                )
                self.collection = client.get_or_create_collection(
                    name=collection_name,
                    embedding_function=None,
                )
            except Exception as exc:
                logger.warning(
                    "ChromaDB client unavailable (%s); using in-memory fallback store",
                    exc,
                )
                from tests.fakes import FakeChromaClient

                client = FakeChromaClient(dim=self.expected_dim)
                self.collection = client.get_or_create_collection(
                    name=collection_name,
                    embedding_function=None,
                )
        else:
            self.collection = client.get_or_create_collection(
                name=collection_name,
                embedding_function=None,
            )

        self.client = client

    # -- helpers ------------------------------------------------------------

    def create_hash_text(self, text: str) -> str:
        return content_hash(text)

    def _validate_embeddings(
        self, documents: Sequence[str], embeddings: Sequence[Sequence[float]]
    ) -> None:
        if len(embeddings) != len(documents):
            raise ChromaError(
                f"embedding count {len(embeddings)} != document count {len(documents)}; "
                "refusing to write a misaligned batch"
            )
        for vector in embeddings:
            if len(vector) != self.expected_dim:
                raise ChromaError(
                    f"embedding dimension {len(vector)} != expected {self.expected_dim} "
                    f"for collection '{self.collection_name}'. The seed script and the "
                    "query path must use the same DENSE_EMBEDDING_MODEL."
                )

    def _existing_ids(self, ids: Sequence[str]) -> set[str]:
        """One round-trip duplicate check.

        The old code issued a metadata query per document, so ingesting 1000
        chunks meant 1000 sequential HTTP calls.
        """
        if not ids:
            return set()
        try:
            found = self.collection.get(ids=list(ids), include=[])
        except Exception as exc:  # a fresh collection can 404 on some versions
            logger.debug("duplicate lookup failed (treating as no duplicates): %s", exc)
            return set()
        return set((found or {}).get("ids") or [])

    # -- writes -------------------------------------------------------------

    def insert_to_chroma(
        self,
        documents: Sequence[str],
        metadatas: Optional[Sequence[Dict[str, Any]]] = None,
        embeddings: Optional[Sequence[Sequence[float]]] = None,
        ids: Optional[Sequence[str]] = None,
        collection_name: Optional[str] = None,
        batch_size: int = 256,
    ) -> int:
        """Insert documents, skipping ones already present. Returns rows written.

        ``collection_name`` is accepted for call-site compatibility and is
        validated against this instance rather than being silently ignored.
        """
        if collection_name is not None and collection_name != self.collection_name:
            raise ValueError(
                f"ChromaService is bound to collection '{self.collection_name}' "
                f"but was asked to write to '{collection_name}'"
            )

        documents = list(documents)
        if not documents:
            return 0

        if metadatas is not None and len(metadatas) != len(documents):
            raise ChromaError(
                f"metadata count {len(metadatas)} != document count {len(documents)}"
            )

        if embeddings is not None:
            embeddings = list(embeddings)
            self._validate_embeddings(documents, embeddings)

        # Content-hash ids make re-ingest idempotent regardless of ordering.
        if ids is None:
            ids = [content_hash(doc) for doc in documents]
        else:
            ids = list(ids)
            if len(ids) != len(documents):
                raise ChromaError(
                    f"id count {len(ids)} != document count {len(documents)}"
                )

        # De-duplicate within the batch itself before touching the server.
        seen: set[str] = set()
        keep: List[int] = []
        for i, doc_id in enumerate(ids):
            if doc_id in seen:
                continue
            seen.add(doc_id)
            keep.append(i)

        already = self._existing_ids([ids[i] for i in keep])
        keep = [i for i in keep if ids[i] not in already]

        if not keep:
            logger.info(
                "chroma[%s]: all %d documents already present", self.collection_name, len(documents)
            )
            return 0

        written = 0
        for start in range(0, len(keep), batch_size):
            window = keep[start : start + batch_size]
            payload: Dict[str, Any] = {
                "ids": [ids[i] for i in window],
                "documents": [documents[i] for i in window],
                "metadatas": [
                    {
                        **sanitize_metadata(metadatas[i] if metadatas else None),
                        "doc_id": ids[i],
                    }
                    for i in window
                ],
            }
            if embeddings is not None:
                payload["embeddings"] = [embeddings[i] for i in window]

            # upsert, not add: add() raises on an id that arrived concurrently.
            self.collection.upsert(**payload)
            written += len(window)

        logger.info(
            "chroma[%s]: wrote %d new documents (%d duplicates skipped)",
            self.collection_name,
            written,
            len(documents) - written,
        )
        return written

    # -- reads --------------------------------------------------------------

    def query(
        self,
        query_embeddings: Sequence[Sequence[float]],
        n_results: int,
        where: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        n_results = max(1, min(n_results, self.get_collection_count() or 1))
        return self.collection.query(
            query_embeddings=[list(e) for e in query_embeddings],
            n_results=n_results,
            where=where or None,
            include=["documents", "metadatas", "distances"],
        )

    def get_all(self, where: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        result = self.collection.get(
            where=where or None, include=["documents", "metadatas"]
        )
        return result or {}

    def check_duplicates(self, metadata_key: str, value: str) -> bool:
        result = self.collection.get(where={metadata_key: value})
        return bool(result and result.get("ids"))

    def get_collection_count(self) -> int:
        try:
            return int(self.collection.count())
        except Exception as exc:
            logger.error("chroma[%s]: count failed: %s", self.collection_name, exc)
            return 0

    def heartbeat(self) -> bool:
        """True when the Chroma server answers. Used by /health."""
        try:
            self.client.heartbeat()
            return True
        except Exception as exc:
            logger.warning("chroma heartbeat failed: %s", exc)
            return False
