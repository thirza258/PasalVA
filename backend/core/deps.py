"""Lazy, cached providers for the heavy singletons.

Everything resolves through FastAPI's dependency system, so tests can swap in
fakes via ``app.dependency_overrides`` and nothing heavy is constructed until a
request actually needs it.
"""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # import-time-free type hints
    from core.app_pipeline import AppPipeline
    from services.history_service import HistoryService
    from services.ingestion_service import IngestionService
    from services.legal_intelligence_service import LegalIntelligenceService
    from services.model_registry import ModelRegistry
    from services.platform_service import PlatformService
    from services.speech_service import SpeechService


@lru_cache(maxsize=1)
def get_pipeline() -> "AppPipeline":
    from core.app_pipeline import AppPipeline

    return AppPipeline()


@lru_cache(maxsize=1)
def get_speech_service() -> "SpeechService":
    from services.speech_service import SpeechService

    return SpeechService()


@lru_cache(maxsize=1)
def get_legal_service() -> "LegalIntelligenceService":
    from services.legal_intelligence_service import get_legal_intelligence_service

    return get_legal_intelligence_service()


@lru_cache(maxsize=1)
def get_history() -> "HistoryService":
    from services.history_service import get_history_service

    return get_history_service()


@lru_cache(maxsize=1)
def get_ingestion() -> "IngestionService":
    from services.ingestion_service import get_ingestion_service

    return get_ingestion_service()


@lru_cache(maxsize=1)
def get_platform() -> "PlatformService":
    from services.platform_service import get_platform_service

    return get_platform_service()


@lru_cache(maxsize=1)
def get_models() -> "ModelRegistry":
    from services.model_registry import get_model_registry

    return get_model_registry()


def reset_dependencies() -> None:
    """Drop cached singletons. Used by tests and by config reloads."""
    get_pipeline.cache_clear()
    get_speech_service.cache_clear()
    get_legal_service.cache_clear()
    get_history.cache_clear()
    get_ingestion.cache_clear()
    get_platform.cache_clear()
    get_models.cache_clear()

    # Also clear module-level singletons that were created before this cache
    # existed. Tests rely on a clean slate between configurations.
    from services.benchmark_service import BenchmarkEvaluator  # noqa: F401
    from services.history_service import reset_history_service
    from services.ingestion_service import reset_ingestion_service
    from services.legal_intelligence_service import reset_legal_intelligence_service
    from services.model_registry import reset_model_registry
    from services.platform_service import reset_platform_service

    reset_history_service()
    reset_ingestion_service()
    reset_legal_intelligence_service()
    reset_model_registry()
    reset_platform_service()