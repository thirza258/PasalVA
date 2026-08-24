"""Lazy, cached providers for the heavy singletons.

``api/routes/chat.py`` used to build an ``AppPipeline`` at module scope and
``common/utils.py`` a ``SpeechService``. Importing either module therefore
downloaded Whisper, VITS and a cross-encoder, opened a ChromaDB connection and
shelled out to ``ollama pull`` — before a single request had arrived, and
during test collection.

Everything now resolves through FastAPI's dependency system, which means tests
can swap in fakes via ``app.dependency_overrides`` and nothing heavy is
constructed until a request actually needs it.
"""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # import-time-free type hints
    from core.app_pipeline import AppPipeline
    from services.speech_service import SpeechService


@lru_cache(maxsize=1)
def get_pipeline() -> "AppPipeline":
    from core.app_pipeline import AppPipeline

    return AppPipeline()


@lru_cache(maxsize=1)
def get_speech_service() -> "SpeechService":
    from services.speech_service import SpeechService

    return SpeechService()


def reset_dependencies() -> None:
    """Drop cached singletons. Used by tests and by config reloads."""
    get_pipeline.cache_clear()
    get_speech_service.cache_clear()
