"""Single source of truth for producing dense vectors.

The seed script used to hardcode ``embeddinggemma`` (768-d) while the query path
read ``Qwen/Qwen3-Embedding-0.6B`` from settings (1024-d), both against the same
collection. Nothing errored — the collection simply could never be searched.
Both paths now go through :class:`EmbeddingService`.
"""

from __future__ import annotations

import logging
from math import ceil
from typing import Any, List, Optional, Sequence

from core.config import get_settings

logger = logging.getLogger(__name__)


class EmbeddingError(RuntimeError):
    """Raised when embeddings cannot be produced or have the wrong shape."""


class EmbeddingService:
    def __init__(self, client: Any = None, model: Optional[str] = None):
        settings = get_settings()
        self.model = model or settings.DENSE_EMBEDDING_MODEL
        self.expected_dim = settings.EMBEDDING_DIM
        self.batch_size = settings.EMBEDDING_BATCH_SIZE
        self.query_prefix = settings.EMBEDDING_QUERY_PREFIX
        self.document_prefix = settings.EMBEDDING_DOCUMENT_PREFIX
        self._client = client
        self._base_url = settings.LLM_BASE_URL

    @property
    def client(self) -> Any:
        # Lazy so importing this module does not require the ollama package.
        if self._client is None:
            import ollama

            self._client = ollama.Client(host=self._base_url)
        return self._client

    # -- internals ----------------------------------------------------------

    @staticmethod
    def _normalise_text(text: str) -> str:
        return " ".join(str(text).split())

    def _embed_batch(self, texts: Sequence[str]) -> List[List[float]]:
        response = self.client.embed(model=self.model, input=list(texts))
        # ollama-python returns an object in newer versions, a dict in older.
        vectors = (
            response.get("embeddings")
            if isinstance(response, dict)
            else getattr(response, "embeddings", None)
        )
        if not vectors:
            raise EmbeddingError(
                f"Ollama returned no embeddings for model '{self.model}'. "
                f"Is it pulled? Try: ollama pull {self.model}"
            )
        return [list(v) for v in vectors]

    def _check_dim(self, vectors: Sequence[Sequence[float]]) -> None:
        if not vectors:
            return
        dim = len(vectors[0])
        if dim != self.expected_dim:
            raise EmbeddingError(
                f"Model '{self.model}' produced {dim}-dimensional vectors but "
                f"EMBEDDING_DIM is {self.expected_dim}. Set EMBEDDING_DIM={dim} "
                "and re-seed the collection — mixing dimensions corrupts it."
            )

    # -- public API ---------------------------------------------------------

    def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        """Embed corpus chunks. Raises rather than returning a short list.

        The old implementation swallowed per-batch failures and returned fewer
        vectors than documents, which then silently misaligned every id,
        document and metadata downstream.
        """
        texts = [self._normalise_text(t) for t in texts]
        if not texts:
            return []

        prefixed = [f"{self.document_prefix}{t}" for t in texts]
        out: List[List[float]] = []
        total_batches = ceil(len(prefixed) / self.batch_size)

        for i in range(0, len(prefixed), self.batch_size):
            batch = prefixed[i : i + self.batch_size]
            vectors = self._embed_batch(batch)
            if len(vectors) != len(batch):
                raise EmbeddingError(
                    f"batch {i // self.batch_size + 1}: asked for {len(batch)} "
                    f"embeddings, got {len(vectors)}"
                )
            self._check_dim(vectors)
            out.extend(vectors)
            logger.info(
                "embedded batch %d/%d (%d docs)",
                i // self.batch_size + 1,
                total_batches,
                len(batch),
            )

        if len(out) != len(texts):
            raise EmbeddingError(
                f"expected {len(texts)} embeddings, produced {len(out)}"
            )
        return out

    def embed_query(self, text: str) -> List[float]:
        clean = self._normalise_text(text)
        if not clean:
            raise EmbeddingError("cannot embed an empty query")
        vectors = self._embed_batch([f"{self.query_prefix}{clean}"])
        self._check_dim(vectors)
        return vectors[0]
