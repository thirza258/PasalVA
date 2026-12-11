"""Shared reliability primitives for the legal research pipeline.

The pipeline needs one vocabulary for failures, retries and degraded stages.
Before this module each service caught ``Exception`` and either returned an
empty list or silently fell through, which made "the corpus has no match" and
"ChromaDB is down" indistinguishable to an operator.

Everything here is dependency-free and synchronous. The FastAPI layer wraps
these primitives; it does not reimplement them.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, Optional, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class ErrorCategory(str, Enum):
    """Stable categories used in API responses and monitoring."""

    INPUT_VALIDATION = "input_validation"
    EMPTY_RETRIEVAL = "empty_retrieval"
    DATABASE_UNAVAILABLE = "database_unavailable"
    EMBEDDING_FAILURE = "embedding_failure"
    RERANKER_FAILURE = "reranker_failure"
    LLM_TIMEOUT = "llm_timeout"
    LLM_FAILURE = "llm_failure"
    EXTERNAL_API_FAILURE = "external_api_failure"
    INVALID_MODEL_OUTPUT = "invalid_model_output"
    CITATION_VALIDATION_FAILURE = "citation_validation_failure"
    INGESTION_FAILURE = "ingestion_failure"
    TIMEOUT = "timeout"
    AUTHENTICATION = "authentication"
    RATE_LIMITED = "rate_limited"
    INTERNAL = "internal"


class PasalVAError(Exception):
    """Base class for classified application errors."""

    category: ErrorCategory = ErrorCategory.INTERNAL
    retryable = False
    status_code = 500
    safe_message = "Terjadi kesalahan internal."

    def __init__(
        self,
        message: str = "",
        *,
        stage: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message or self.safe_message)
        self.message = message or self.safe_message
        self.stage = stage
        self.details = details or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "category": self.category.value,
            "message": self.safe_message,
            "internal_message": self.message,
            "stage": self.stage,
            "retryable": self.retryable,
            "details": self.details,
        }


class InputValidationError(PasalVAError):
    category = ErrorCategory.INPUT_VALIDATION
    status_code = 422
    safe_message = "Permintaan tidak valid."


class AuthenticationError(PasalVAError):
    category = ErrorCategory.AUTHENTICATION
    status_code = 401
    safe_message = "Autentikasi diperlukan."


class RateLimitError(PasalVAError):
    category = ErrorCategory.RATE_LIMITED
    status_code = 429
    safe_message = "Terlalu banyak permintaan. Coba lagi nanti."


class EmptyRetrievalError(PasalVAError):
    category = ErrorCategory.EMPTY_RETRIEVAL
    status_code = 200
    safe_message = "Tidak ada bukti hukum yang ditemukan."


class DatabaseUnavailableError(PasalVAError):
    category = ErrorCategory.DATABASE_UNAVAILABLE
    retryable = True
    safe_message = "Penyimpanan vektor tidak dapat diakses."


class EmbeddingFailureError(PasalVAError):
    category = ErrorCategory.EMBEDDING_FAILURE
    retryable = True
    safe_message = "Layanan embedding gagal."


class RerankerFailureError(PasalVAError):
    category = ErrorCategory.RERANKER_FAILURE
    retryable = True
    safe_message = "Reranker tidak tersedia; hasil fusion digunakan."


class LLMTimeoutError(PasalVAError):
    category = ErrorCategory.LLM_TIMEOUT
    retryable = True
    safe_message = "Model bahasa melewati batas waktu."


class LLMFailureError(PasalVAError):
    category = ErrorCategory.LLM_FAILURE
    retryable = True
    safe_message = "Model bahasa gagal menghasilkan jawaban."


class ExternalAPIError(PasalVAError):
    category = ErrorCategory.EXTERNAL_API_FAILURE
    retryable = True
    safe_message = "Layanan eksternal tidak tersedia."


class InvalidModelOutputError(PasalVAError):
    category = ErrorCategory.INVALID_MODEL_OUTPUT
    safe_message = "Keluaran model tidak sesuai skema."


class CitationValidationError(PasalVAError):
    category = ErrorCategory.CITATION_VALIDATION_FAILURE
    safe_message = "Validasi sitasi gagal."


class StageTimeoutError(PasalVAError):
    category = ErrorCategory.TIMEOUT
    retryable = True
    safe_message = "Tahap penelitian melewati batas waktu."


@dataclass
class RetryPolicy:
    """Explicit retry policy; validation/auth failures never retry."""

    max_attempts: int = 3
    base_delay_s: float = 0.25
    max_delay_s: float = 4.0
    jitter: float = 0.15
    retryable_categories: tuple[ErrorCategory, ...] = (
        ErrorCategory.DATABASE_UNAVAILABLE,
        ErrorCategory.EMBEDDING_FAILURE,
        ErrorCategory.RERANKER_FAILURE,
        ErrorCategory.LLM_TIMEOUT,
        ErrorCategory.LLM_FAILURE,
        ErrorCategory.EXTERNAL_API_FAILURE,
        ErrorCategory.TIMEOUT,
    )

    def should_retry(self, exc: BaseException, attempt: int) -> bool:
        if attempt >= self.max_attempts:
            return False
        if isinstance(exc, PasalVAError):
            return exc.retryable and exc.category in self.retryable_categories
        # Unknown exceptions are not blindly retried: they may be programming
        # errors or deterministic validation failures.
        return False

    def delay(self, attempt: int) -> float:
        raw = min(self.base_delay_s * (2 ** max(attempt - 1, 0)), self.max_delay_s)
        return raw + random.uniform(0, raw * self.jitter)


def call_with_retry(
    fn: Callable[[], T],
    *,
    policy: Optional[RetryPolicy] = None,
    on_retry: Optional[Callable[[int, BaseException, float], None]] = None,
) -> T:
    """Call ``fn`` under ``policy``. Re-raises the last classified failure."""
    policy = policy or RetryPolicy()
    attempt = 0
    while True:
        attempt += 1
        try:
            return fn()
        except BaseException as exc:  # classified below, then re-raised
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            if not policy.should_retry(exc, attempt):
                raise
            wait = policy.delay(attempt)
            if on_retry:
                on_retry(attempt, exc, wait)
            else:
                logger.warning(
                    "retrying %s after attempt %d/%d in %.2fs: %s",
                    getattr(fn, "__name__", "call"),
                    attempt,
                    policy.max_attempts,
                    wait,
                    exc,
                )
            time.sleep(wait)


class CircuitBreaker:
    """Small thread-safe circuit breaker for external providers."""

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout_s: float = 30.0,
    ):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout_s = recovery_timeout_s
        self._failures = 0
        self._opened_at: Optional[float] = None
        self._lock = threading.Lock()

    @property
    def state(self) -> str:
        with self._lock:
            if self._opened_at is None:
                return "closed"
            if time.monotonic() - self._opened_at >= self.recovery_timeout_s:
                return "half_open"
            return "open"

    def before_call(self) -> None:
        state = self.state
        if state == "open":
            raise ExternalAPIError(
                f"Circuit breaker '{self.name}' is open.", stage=self.name
            )
        if state == "half_open":
            # One probe is allowed; the result decides the next state.
            self._opened_at = None

    def record_success(self) -> None:
        with self._lock:
            self._failures = 0
            self._opened_at = None

    def record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self.failure_threshold:
                self._opened_at = time.monotonic()

    def snapshot(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "state": self.state,
            "failures": self._failures,
        }


@dataclass
class FallbackRecord:
    """Recorded whenever a stage continues with reduced guarantees."""

    stage: str
    category: str
    message: str
    fallback: str
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "stage": self.stage,
            "category": self.category,
            "message": self.message,
            "fallback": self.fallback,
            "metadata": self.metadata,
        }