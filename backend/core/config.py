from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings.

    Every value can be overridden through the environment or a `.env` file.
    pydantic-settings reads the environment itself, so there is no need to call
    `os.getenv` for the defaults.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- PostgreSQL ---------------------------------------------------------
    DB_USER: str = "pasal_user"
    DB_PASSWORD: str = "pasal_password"
    DB_HOST: str = "localhost"
    DB_PORT: str = "5432"
    DB_NAME: str = "pasal_db"

    # --- ChromaDB -----------------------------------------------------------
    # Was hardcoded to localhost:8011 inside ChromaService, which made the app
    # impossible to run from a container.
    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8011
    CHROMA_SSL: bool = False

    DENSE_RAG_COLLECTION: str = "pasal_dense_rag"
    # BM25 reads the same collection the dense index writes. A separate
    # "pasal_sparse_rag" collection existed but nothing ever populated it, so
    # the sparse half of the hybrid retriever always returned nothing.
    SPARSE_RAG_COLLECTION: str = "pasal_dense_rag"

    # --- Embeddings ---------------------------------------------------------
    # This name is used by BOTH the seed script and the query path. They used to
    # disagree ("embeddinggemma" when seeding, "Qwen/Qwen3-Embedding-0.6B" when
    # querying), which silently produced a collection that could never be
    # searched. EMBEDDING_DIM is asserted against the vectors Ollama returns so
    # a mismatch fails loudly instead of corrupting the collection.
    DENSE_EMBEDDING_MODEL: str = "bge-m3"
    EMBEDDING_DIM: int = 1024
    EMBEDDING_BATCH_SIZE: int = 64

    # Some embedding models want an asymmetric prefix on queries vs documents.
    # Empty by default (bge-m3 needs none); set for e5/qwen3-style models.
    EMBEDDING_QUERY_PREFIX: str = ""
    EMBEDDING_DOCUMENT_PREFIX: str = ""

    # --- Retrieval ----------------------------------------------------------
    TOP_K: int = 5
    # How many candidates each retriever returns before fusion/reranking.
    # Fusing top-5 lists throws away most of the signal a reranker could use.
    CANDIDATE_K: int = 20
    RRF_K: int = 60
    USE_HYBRID_RETRIEVAL: bool = True

    # --- Reranking / CRAG evaluator ----------------------------------------
    # ms-marco-MiniLM-L-6-v2 is English-only and scores close to noise on
    # Indonesian text. RERANKER_MODEL must be multilingual.
    RERANKER_MODEL: str = "BAAI/bge-reranker-v2-m3"
    RERANKER_MAX_LENGTH: int = 512

    # CRAG confidence bands over sigmoid-normalised reranker scores (0..1).
    # These were all 0.0, which made every document "correct" and turned the
    # corrective step into a no-op. See docs/rag.md for how to recalibrate.
    upper_threshold: float = 0.55
    lower_threshold: float = 0.20
    strip_threshold: float = 0.25

    # --- LLM ----------------------------------------------------------------
    LLM_PROVIDER: Literal["openrouter", "ollama", "mock", "openai_compatible"] = "openrouter"
    LLM_MODEL: str = "meta-llama/llama-3.3-70b-instruct:free"
    LLM_BASE_URL: str = "http://127.0.0.1:11434"
    LLM_TEMPERATURE: float = 0.2
    LLM_NUM_CTX: int = 4096
    LLM_HISTORY_SIZE: int = 5
    # Pulling a multi-GB model as a side effect of constructing a service is a
    # surprising, slow, failure-prone thing to do. Off by default.
    LLM_AUTO_PULL: bool = False

    # --- OpenRouter Orchestrator --------------------------------------------
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    # Default free model from OpenRouter for legal intelligence orchestration
    OPENROUTER_MODEL: str = "meta-llama/llama-3.3-70b-instruct:free"
    # Free tier models are rotated per call so one model's rate limit does not
    # stall the whole pipeline. Comma-separated; the default model is always
    # included. Set OPENROUTER_SHUFFLE_FREE_MODELS=false to pin OPENROUTER_MODEL.
    OPENROUTER_FREE_MODELS: str = (
        "meta-llama/llama-3.3-70b-instruct:free,"
        "google/gemini-2.0-flash-exp:free,"
        "deepseek/deepseek-r1:free,"
        "qwen/qwen-2.5-72b-instruct:free,"
        "mistralai/mistral-small-3.1-24b-instruct:free"
    )
    OPENROUTER_SHUFFLE_FREE_MODELS: bool = True
    OPENROUTER_PLANNER_MODEL: str = ""
    OPENROUTER_RESEARCHER_MODEL: str = ""
    OPENROUTER_AUDITOR_MODEL: str = ""
    OPENROUTER_ADJUDICATOR_MODEL: str = ""
    OPENROUTER_TIMEOUT: int = 45
    OPENROUTER_MAX_RETRIES: int = 3

    # --- Generic OpenAI-compatible provider ---------------------------------
    OPENAI_COMPATIBLE_API_KEY: str = ""
    OPENAI_COMPATIBLE_BASE_URL: str = ""
    OPENAI_COMPATIBLE_MODEL: str = ""

    # --- Legal Intelligence & Multi-Agent -----------------------------------
    ENABLE_MULTI_AGENT: bool = True
    ENABLE_GRAPH_RETRIEVAL: bool = True
    ENABLE_HIERARCHICAL_RETRIEVAL: bool = True
    LEGAL_BENCHMARK_PATH: str = "backend/seed/data/indonesian_legal_benchmark.json"

    # --- Research pipeline budgets -----------------------------------------
    # Research depth controls candidate fan-out, graph expansion and agent
    # budgets. The API never lets a caller exceed these process-wide ceilings.
    RESEARCH_MAX_QUERY_CHARS: int = 4000
    RESEARCH_DEFAULT_DEPTH: Literal["quick", "standard", "comprehensive"] = "standard"
    RESEARCH_QUICK_TOP_K: int = 4
    RESEARCH_STANDARD_TOP_K: int = 8
    RESEARCH_COMPREHENSIVE_TOP_K: int = 14
    RESEARCH_MAX_SUBTASKS: int = 6
    RESEARCH_PARALLELISM: int = 4
    RESEARCH_STAGE_TIMEOUT_S: float = 45.0
    RESEARCH_TOTAL_TIMEOUT_S: float = 120.0
    RETRIEVAL_MAX_RETRIES: int = 2
    GRAPH_EXPANSION_DEPTH: int = 2

    # --- Fusion -------------------------------------------------------------
    # ``rrf`` is the benchmarked baseline. ``weighted`` is available for
    # experiments but must not be enabled without running ILR-Bench.
    FUSION_MODE: Literal["rrf", "weighted"] = "rrf"
    RRF_DENSE_WEIGHT: float = 1.0
    RRF_SPARSE_WEIGHT: float = 1.0
    RETRIEVAL_DENSE_CANDIDATES: int = 20
    RETRIEVAL_SPARSE_CANDIDATES: int = 20

    # --- Evidence assessment ------------------------------------------------
    CRAG_SUFFICIENT_COVERAGE: float = 0.68
    CRAG_MINIMUM_AUTHORITY: float = 0.50
    CRAG_MIN_DIVERSITY: int = 2
    CRAG_TEMPORAL_VALIDATION: bool = True
    ENABLE_CORRECTIVE_RETRIEVAL: bool = True
    MAX_CORRECTIVE_ATTEMPTS: int = 1

    # --- Persistence / platform --------------------------------------------
    DATA_DIR: str = "data"
    INGESTION_DATA_DIR: str = "data/ingestion"
    HISTORY_DATA_DIR: str = "data/history"
    BENCHMARK_RUNS_DIR: str = "data/benchmark_runs"
    BENCHMARK_REGRESSION_THRESHOLDS: str = (
        "recall_at_k=0.05,mrr=0.05,citation_precision=0.05,"
        "abstention_accuracy=0.05"
    )
    OBSERVABILITY_MAX_TRACES: int = 500
    INGESTION_MAX_DOCUMENT_BYTES: int = 20 * 1024 * 1024
    INGESTION_ALLOWED_HOSTS: str = (
        "pasal.id,www.pasal.id,peraturan.go.id,www.peraturan.go.id,"
        "peraturan.bpk.go.id,jdih.go.id,www.mahkamahagung.go.id,"
        "putusan3.mahkamahagung.go.id,mkri.id,www.mkri.id"
    )
    INGESTION_USER_AGENT: str = "PasalVA-Ingestion/2.0 (+https://github.com/thirza258/PasalVA)"

    # --- API / security -----------------------------------------------------
    APP_ENV: Literal["development", "staging", "production", "test"] = "development"
    ADMIN_API_KEY: str = ""
    REQUIRE_ADMIN_AUTH: bool = True
    RATE_LIMIT_PER_MINUTE: int = 120
    RATE_LIMIT_ADMIN_PER_MINUTE: int = 30
    MAX_REQUEST_BYTES: int = 2 * 1024 * 1024
    REQUEST_ID_HEADER: str = "X-Request-ID"
    TRUSTED_HOSTS_ENABLED: bool = True

    # --- Speech -------------------------------------------------------------
    TTS_MODEL: str = "facebook/mms-tts-ind"
    STT_MODEL: str = "openai/whisper-small"
    STT_LANGUAGE: str = "id"
    # Whisper's receptive field is 30s; longer audio needs chunked long-form
    # decoding rather than being silently truncated.
    STT_CHUNK_LENGTH_S: float = 30.0
    TTS_MAX_CHARS: int = 600

    # --- Pasal.id API -------------------------------------------------------
    PASAL_BASE_URL: str = "https://pasal.id/api/v1"
    # Empty rather than the literal string "Secret Key", which is truthy and so
    # sailed past every `if not api_key` guard on its way to a 401.
    PASAL_API_KEY: str = ""
    PASAL_TIMEOUT: int = 10
    PASAL_MIN_REQUEST_INTERVAL: float = 0.5
    PASAL_MAX_RETRIES: int = 2
    # When the corpus is already seeded, live API top-ups are usually unwanted.
    PASAL_LIVE_FALLBACK: bool = True

    # --- Ingestion ----------------------------------------------------------
    CHUNK_SIZE: int = 800
    CHUNK_OVERLAP: int = 150

    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    CORS_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5190,http://127.0.0.1:5190,"
        "http://0.0.0.0:5190,http://localhost:8050,"
        "https://law.nevatal.id,http://law.nevatal.id"
    )
    ALLOWED_HOSTS: str = (
        "law.nevatal.id,*.nevatal.id,localhost,127.0.0.1,0.0.0.0,backend,"
        "frontend,testserver"
    )
    CSRF_TRUSTED_ORIGINS: str = (
        "https://law.nevatal.id,http://law.nevatal.id,"
        "http://localhost:5190,http://127.0.0.1:5190,"
        "http://localhost:5173,http://127.0.0.1:5173"
    )

    @field_validator("upper_threshold", "lower_threshold", "strip_threshold")
    @classmethod
    def _in_unit_interval(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("thresholds are probabilities and must be in [0, 1]")
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        for o in self.CSRF_TRUSTED_ORIGINS.split(","):
            cleaned = o.strip()
            if cleaned and cleaned not in origins:
                origins.append(cleaned)
        return origins

    @property
    def allowed_hosts_list(self) -> list[str]:
        return [h.strip() for h in self.ALLOWED_HOSTS.split(",") if h.strip()]

    @property
    def ingestion_allowed_hosts(self) -> list[str]:
        return [
            h.strip().lower()
            for h in self.INGESTION_ALLOWED_HOSTS.split(",")
            if h.strip()
        ]

    @property
    def benchmark_regression_thresholds(self) -> dict[str, float]:
        thresholds: dict[str, float] = {}
        for item in self.BENCHMARK_REGRESSION_THRESHOLDS.split(","):
            if "=" not in item:
                continue
            key, _, value = item.partition("=")
            try:
                thresholds[key.strip()] = float(value)
            except ValueError:
                continue
        return thresholds

    @property
    def data_root(self) -> Path:
        return Path(self.DATA_DIR)

    def data_path(self, configured: str) -> Path:
        """Resolve a configured storage directory beneath ``DATA_DIR``.

        Values are deliberately relative to the process working directory so
        the default deployment writes into ``backend/data`` without requiring
        an env override. Callers create the directory lazily.
        """
        path = Path(configured)
        if not path.is_absolute():
            path = Path.cwd() / path
        return path

    @property
    def DATABASE_CONFIG(self) -> dict:
        return {
            "user": self.DB_USER,
            "password": self.DB_PASSWORD,
            "host": self.DB_HOST,
            "port": self.DB_PORT,
            "database": self.DB_NAME,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
