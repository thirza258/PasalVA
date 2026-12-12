"""Shared fixtures.

The suite is designed to run on a machine that has none of the heavy runtime
dependencies installed (torch, transformers, sentence-transformers, chromadb,
ollama). Application code imports those lazily, inside the function that needs
them, so plain unit tests never trigger the import at all. The few modules that
are still needed at import time get a minimal stub here — and only when the
real package is genuinely absent, so a full install exercises the real thing.
"""

from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _stub_missing(name: str, factory) -> None:
    """Install a stub module only if the real one cannot be imported."""
    if name in sys.modules:
        return
    try:
        importlib.import_module(name)
    except ImportError:
        module = factory()
        module.__stub__ = True
        sys.modules[name] = module


def _torch_stub() -> types.ModuleType:
    module = types.ModuleType("torch")
    module.cuda = types.SimpleNamespace(is_available=lambda: False)
    module.float16 = "float16"
    module.float32 = "float32"
    return module


_stub_missing("torch", _torch_stub)


@pytest.fixture(autouse=True)
def _isolated_settings(monkeypatch, tmp_path):
    """Deterministic settings for every test, with the singleton cache cleared.

    Without this, `get_settings`' lru_cache leaks a developer's local `.env`
    into the suite and one test's overrides into the next.
    """
    from core.config import get_settings

    for key, value in {
        "CHROMA_HOST": "localhost",
        "CHROMA_PORT": "8011",
        "DENSE_RAG_COLLECTION": "test_collection",
        "SPARSE_RAG_COLLECTION": "test_collection",
        "DENSE_EMBEDDING_MODEL": "test-embed",
        "EMBEDDING_DIM": "8",
        "EMBEDDING_BATCH_SIZE": "4",
        "TOP_K": "3",
        "CANDIDATE_K": "10",
        "RRF_K": "60",
        "upper_threshold": "0.55",
        "lower_threshold": "0.20",
        "strip_threshold": "0.25",
        "PASAL_API_KEY": "",
        "LLM_AUTO_PULL": "false",
        "OPENROUTER_DISCOVER_FREE_MODELS": "false",
        "OPENROUTER_FREE_MODELS": "",
        "LOG_LEVEL": "WARNING",
    }.items():
        monkeypatch.setenv(key, value)

    # An empty .env keeps pydantic-settings from reading the repo's real one.
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("")

    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _reset_dependency_cache():
    from core.deps import reset_dependencies

    reset_dependencies()
    # The rate limiter is a process-global, so a long suite would otherwise
    # exhaust the per-client bucket and turn endpoint assertions into 429s.
    try:
        from server import rate_limiter

        rate_limiter.reset()
    except Exception:
        pass
    yield
    reset_dependencies()


# -- building blocks --------------------------------------------------------


@pytest.fixture
def fake_chroma_client():
    from tests.fakes import FakeChromaClient

    return FakeChromaClient(dim=8)


@pytest.fixture
def chroma_service(fake_chroma_client):
    from services.chroma_service import ChromaService

    return ChromaService(
        collection_name="test_collection", client=fake_chroma_client, expected_dim=8
    )


@pytest.fixture
def embedding_service():
    from services.embedding_service import EmbeddingService
    from tests.fakes import FakeOllamaEmbedClient

    return EmbeddingService(client=FakeOllamaEmbedClient(dim=8), model="test-embed")


@pytest.fixture
def dense_service(chroma_service, embedding_service):
    from services.rag_service import DenseRAGService

    return DenseRAGService(
        chroma_client=chroma_service, embedding_service=embedding_service
    )


@pytest.fixture
def sparse_service(chroma_service):
    from services.rag_service import SparseRAGService

    return SparseRAGService(chroma_client=chroma_service)


@pytest.fixture
def evaluator():
    from services.evaluator_service import EvaluatorService
    from tests.fakes import FakeCrossEncoder

    return EvaluatorService(model=FakeCrossEncoder())


@pytest.fixture
def llm_service():
    from services.llm_service import LLMService
    from tests.fakes import FakeChatModel

    return LLMService(
        model=FakeChatModel(answer="Jawaban uji.", keywords=["konsumen", "hak"])
    )


@pytest.fixture
def hybrid_pipeline(dense_service, sparse_service, evaluator):
    from services.pipeline_service import HybridRAGPipeline

    return HybridRAGPipeline(
        dense_service=dense_service, sparse_service=sparse_service, evaluator=evaluator
    )


@pytest.fixture
def speech_service():
    from tests.fakes import FakeSpeechService

    return FakeSpeechService()


@pytest.fixture
def pasal_service():
    from tests.fakes import FakePasalService

    return FakePasalService(configured=False)


@pytest.fixture
def app_pipeline(hybrid_pipeline, llm_service, evaluator, pasal_service, speech_service):
    from core.app_pipeline import AppPipeline

    return AppPipeline(
        retrieval=hybrid_pipeline,
        llm_service=llm_service,
        evaluator_service=evaluator,
        pasal_service=pasal_service,
        speech_service=speech_service,
    )


# -- corpus -----------------------------------------------------------------

SAMPLE_DOCS = [
    "Setiap orang berhak atas pengakuan, jaminan, perlindungan, dan kepastian "
    "hukum yang adil serta perlakuan yang sama di hadapan hukum.",
    "Konsumen berhak atas kenyamanan, keamanan, dan keselamatan dalam "
    "mengonsumsi barang dan/atau jasa.",
    "Pelaku usaha dilarang memproduksi dan/atau memperdagangkan barang yang "
    "tidak memenuhi standar yang dipersyaratkan.",
    "Setiap orang yang dengan sengaja mengakses komputer milik orang lain "
    "tanpa hak dipidana dengan pidana penjara.",
]

SAMPLE_METAS = [
    {"title": "Undang-Undang Dasar 1945", "type": "UUD", "year": 1945, "status": "berlaku"},
    {"title": "UU Perlindungan Konsumen", "type": "UU", "number": "8", "year": 1999,
     "status": "berlaku"},
    {"title": "UU Perlindungan Konsumen", "type": "UU", "number": "8", "year": 1999,
     "status": "berlaku"},
    {"title": "UU ITE", "type": "UU", "number": "11", "year": 2008, "status": "diubah"},
]


@pytest.fixture
def seeded_dense(dense_service):
    dense_service.index_documents(SAMPLE_DOCS, SAMPLE_METAS)
    return dense_service


@pytest.fixture
def seeded_pipeline(hybrid_pipeline):
    hybrid_pipeline.index_documents(SAMPLE_DOCS, SAMPLE_METAS)
    return hybrid_pipeline


# -- HTTP -------------------------------------------------------------------


@pytest.fixture
def client(app_pipeline, speech_service):
    """TestClient with the heavy dependencies overridden by fakes."""
    from fastapi.testclient import TestClient

    from core.deps import get_pipeline, get_speech_service
    from server import app

    app.dependency_overrides[get_pipeline] = lambda: app_pipeline
    app.dependency_overrides[get_speech_service] = lambda: speech_service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
