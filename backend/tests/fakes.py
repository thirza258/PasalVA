"""In-memory stand-ins for ChromaDB, Ollama, the reranker and the LLM.

These are deliberately behavioural rather than ``MagicMock``: they enforce the
same invariants the real services do (dimension agreement, duplicate-id
handling, ranked results), so a test passing against them means something.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


class FakeChromaCollection:
    """Enough of a Chroma collection to exercise our write and query paths."""

    def __init__(self, name: str = "test", dim: int = 8):
        self.name = name
        self.dim = dim
        self._ids: List[str] = []
        self._documents: List[str] = []
        self._metadatas: List[Dict[str, Any]] = []
        self._embeddings: List[List[float]] = []
        self.add_calls = 0
        self.upsert_calls = 0

    # -- writes ---------------------------------------------------------

    def _write(self, ids, documents, metadatas=None, embeddings=None, replace=False):
        metadatas = metadatas or [{} for _ in ids]
        embeddings = embeddings or [[0.0] * self.dim for _ in ids]

        if not (len(ids) == len(documents) == len(metadatas) == len(embeddings)):
            raise ValueError("misaligned add() payload")

        for vector in embeddings:
            if len(vector) != self.dim:
                # Mirrors the real server's dimension check.
                raise ValueError(
                    f"Embedding dimension {len(vector)} does not match "
                    f"collection dimensionality {self.dim}"
                )

        for i, doc_id in enumerate(ids):
            if doc_id in self._ids:
                if not replace:
                    raise ValueError(f"ID already exists: {doc_id}")
                pos = self._ids.index(doc_id)
                self._documents[pos] = documents[i]
                self._metadatas[pos] = dict(metadatas[i])
                self._embeddings[pos] = list(embeddings[i])
                continue
            self._ids.append(doc_id)
            self._documents.append(documents[i])
            self._metadatas.append(dict(metadatas[i]))
            self._embeddings.append(list(embeddings[i]))

    def add(self, ids, documents, metadatas=None, embeddings=None, **_):
        self.add_calls += 1
        self._write(ids, documents, metadatas, embeddings, replace=False)

    def upsert(self, ids, documents, metadatas=None, embeddings=None, **_):
        self.upsert_calls += 1
        self._write(ids, documents, metadatas, embeddings, replace=True)

    # -- reads ----------------------------------------------------------

    def count(self) -> int:
        return len(self._ids)

    def get(self, ids=None, where=None, include=None, **_):
        idx = range(len(self._ids))

        if ids is not None:
            wanted = set(ids)
            idx = [i for i in idx if self._ids[i] in wanted]
        if where:
            idx = [i for i in idx if self._matches(self._metadatas[i], where)]

        idx = list(idx)
        include = include if include is not None else ["documents", "metadatas"]
        out: Dict[str, Any] = {"ids": [self._ids[i] for i in idx]}
        if "documents" in include:
            out["documents"] = [self._documents[i] for i in idx]
        if "metadatas" in include:
            out["metadatas"] = [self._metadatas[i] for i in idx]
        return out

    @staticmethod
    def _matches(metadata: Dict[str, Any], where: Dict[str, Any]) -> bool:
        for key, condition in where.items():
            value = metadata.get(key)
            if isinstance(condition, dict):
                if "$eq" in condition and value != condition["$eq"]:
                    return False
            elif value != condition:
                return False
        return True

    def query(self, query_embeddings, n_results=5, where=None, include=None, **_):
        idx = [
            i
            for i in range(len(self._ids))
            if not where or self._matches(self._metadatas[i], where)
        ]

        vector = list(query_embeddings[0])
        scored = sorted(
            idx, key=lambda i: _cosine_distance(vector, self._embeddings[i])
        )[:n_results]

        return {
            "ids": [[self._ids[i] for i in scored]],
            "documents": [[self._documents[i] for i in scored]],
            "metadatas": [[self._metadatas[i] for i in scored]],
            "distances": [
                [_cosine_distance(vector, self._embeddings[i]) for i in scored]
            ],
        }


def _cosine_distance(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1e-9
    nb = math.sqrt(sum(y * y for y in b)) or 1e-9
    return 1.0 - dot / (na * nb)


class FakeChromaClient:
    def __init__(self, dim: int = 8):
        self.dim = dim
        self.collections: Dict[str, FakeChromaCollection] = {}
        self.heartbeat_ok = True

    def get_or_create_collection(self, name: str, **_) -> FakeChromaCollection:
        if name not in self.collections:
            self.collections[name] = FakeChromaCollection(name=name, dim=self.dim)
        return self.collections[name]

    def heartbeat(self) -> int:
        if not self.heartbeat_ok:
            raise ConnectionError("chroma unreachable")
        return 1


class FakeOllamaEmbedClient:
    """Deterministic bag-of-characters embeddings — no network, no model.

    Similar strings land near each other, which is all the retrieval tests need.
    """

    def __init__(self, dim: int = 8, fail_on: Optional[str] = None):
        self.dim = dim
        self.fail_on = fail_on
        self.calls: List[List[str]] = []

    def embed(self, model: str, input: Sequence[str]):
        texts = list(input)
        self.calls.append(texts)
        if self.fail_on and any(self.fail_on in t for t in texts):
            raise RuntimeError(f"simulated embedding failure for {self.fail_on!r}")
        return {"embeddings": [self._vector(t) for t in texts]}

    def _vector(self, text: str) -> List[float]:
        vector = [0.0] * self.dim
        for token in str(text).lower().split():
            vector[hash(token) % self.dim] += 1.0
        if not any(vector):
            vector[0] = 1.0
        return vector


class FakeCrossEncoder:
    """Reranker whose score is lexical overlap between query and document."""

    def __init__(self, scores: Optional[Dict[str, float]] = None, raw_logits: bool = False):
        self.scores = scores or {}
        self.raw_logits = raw_logits
        self.calls: List[List[List[str]]] = []

    def predict(self, pairs, **_):
        self.calls.append([list(p) for p in pairs])
        out = []
        for query, doc in pairs:
            if doc in self.scores:
                value = self.scores[doc]
            else:
                q = set(str(query).lower().split())
                d = set(str(doc).lower().split())
                value = len(q & d) / max(len(q), 1)
            out.append(_logit(value) if self.raw_logits else value)
        return out


def _logit(p: float) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


class FakeChatModel:
    """Stands in for ChatOllama."""

    class _Response:
        def __init__(self, content: str):
            self.content = content

    def __init__(self, answer: str = "Jawaban uji.", keywords: Optional[List[str]] = None,
                 fail: bool = False, structured_fail: bool = False):
        self.answer = answer
        self.keywords = keywords
        self.fail = fail
        self.structured_fail = structured_fail
        self.prompts: List[str] = []

    def invoke(self, prompt, **_):
        self.prompts.append(prompt)
        if self.fail:
            raise RuntimeError("simulated LLM failure")
        return self._Response(self.answer)

    def with_structured_output(self, schema, **_):
        outer = self

        class _Structured:
            def invoke(self, prompt, **__):
                if outer.structured_fail:
                    raise RuntimeError("simulated structured-output failure")
                return schema(keywords=list(outer.keywords or []))

        return _Structured()


class FakeSpeechService:
    """Speech service that neither loads a model nor touches an audio device."""

    def __init__(self, transcript: str = "apa itu undang-undang",
                 wav: bytes = b"RIFF____WAVEfake", fail_tts: bool = False):
        self.transcript = transcript
        self.wav = wav
        self.fail_tts = fail_tts
        self.tts_sampling_rate = 16000
        self.spoken: List[str] = []
        self.received_audio: List[bytes] = []

    async def transcribe_speech(self, audio_stream) -> str:
        chunks = [chunk async for chunk in audio_stream]
        self.received_audio.append(b"".join(chunks))
        return self.transcript

    async def generate_speech_facebook(self, text: str):
        self.spoken.append(text)
        if self.fail_tts:
            raise RuntimeError("simulated TTS failure")
        if not text or not text.strip():
            return
        for offset in range(0, len(self.wav), 8):
            yield self.wav[offset : offset + 8]


class FakePasalService:
    """Pasal API client backed by a canned response."""

    def __init__(self, response: Optional[Dict[str, Any]] = None, configured: bool = True,
                 fail: bool = False):
        self.response = response if response is not None else _DEFAULT_PASAL_RESPONSE
        self.configured = configured
        self.fail = fail
        self.queries: List[str] = []

    def is_configured(self) -> bool:
        return self.configured

    def search_pasal(self, query: str, **_):
        self.queries.append(query)
        if self.fail:
            from services.pasal_service import PasalAPIError

            raise PasalAPIError("simulated API failure")
        return self.response

    def _get_snippets_and_metadata(self, response):
        from services.pasal_service import PasalService

        return PasalService._get_snippets_and_metadata(self, response)


# Mirrors the documented pasal.id /search response shape: no "metadata" key,
# citation detail lives in "best_passage" and "matching_pasals".
_DEFAULT_PASAL_RESPONSE: Dict[str, Any] = {
    "query": "hak konsumen",
    "total": 2,
    "results": [
        {
            "work_id": 1,
            "score": 0.91,
            "snippet": "Setiap orang berhak atas pengakuan, jaminan, perlindungan, "
                       "dan kepastian hukum yang adil.",
            "matching_pasals": ["28D"],
            "best_passage": {
                "pasal_label": "Pasal 28D",
                "heading": "Hak Asasi Manusia",
                "href": "/peraturan/uud-1945/pasal-28d",
                "work_href": "/peraturan/uud-1945",
            },
            "work": {
                "frbr_uri": "/akn/id/act/1945/uud",
                "title": "Undang-Undang Dasar 1945",
                "type": "UUD",
                "status": "berlaku",
                "year": 1945,
                "number": "-",
            },
        },
        {
            "work_id": 2,
            "score": 0.85,
            "snippet": "Konsumen berhak atas kenyamanan, keamanan, dan keselamatan "
                       "dalam mengonsumsi barang dan/atau jasa.",
            "matching_pasals": ["4"],
            # best_passage is documented as nullable.
            "best_passage": None,
            "work": {
                "frbr_uri": "/akn/id/act/1999/8",
                "title": "Undang-Undang Perlindungan Konsumen",
                "type": "UU",
                "status": "berlaku",
                "year": 1999,
                "number": "8",
            },
        },
        {"work": {"frbr_uri": "/akn/id/act/2000/1"}},  # no snippet: must be skipped
    ],
    "did_you_mean": [{"work_id": 3, "similarity": 0.6,
                      "work": {"frbr_uri": "/akn/id/act/2008/11"}}],
}
