"""Request-scoped tracing and in-process operational metrics.

The legal pipeline previously exposed a stage array but had no execution id,
no store, and no way to answer "is the p95 latency rising?". This module adds a
small, bounded, thread-safe observability layer. It is intentionally not a
replacement for OpenTelemetry: no payloads or prompts are retained, and the
buffer is capped so a long-running process cannot grow without bound.
"""

from __future__ import annotations

import contextvars
import math
import threading
import time
import uuid
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, Iterable, List, Optional

request_id_ctx: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "pasalva_request_id", default=None
)
execution_id_ctx: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "pasalva_execution_id", default=None
)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def current_request_id() -> Optional[str]:
    return request_id_ctx.get()


def current_execution_id() -> Optional[str]:
    return execution_id_ctx.get()


@dataclass
class StageObservation:
    name: str
    status: str
    duration_ms: int
    warnings: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExecutionObservation:
    execution_id: str
    operation: str
    started_at: float
    completed_at: Optional[float] = None
    status: str = "running"
    request_id: Optional[str] = None
    stages: List[StageObservation] = field(default_factory=list)
    errors: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def duration_ms(self) -> int:
        end = self.completed_at or time.time()
        return int((end - self.started_at) * 1000)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "execution_id": self.execution_id,
            "operation": self.operation,
            "request_id": self.request_id,
            "status": self.status,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "duration_ms": self.duration_ms,
            "stages": [
                {
                    "name": s.name,
                    "status": s.status,
                    "duration_ms": s.duration_ms,
                    "warnings": s.warnings,
                    "metadata": s.metadata,
                }
                for s in self.stages
            ],
            "errors": self.errors,
            "metadata": self.metadata,
        }


@dataclass
class RequestObservation:
    request_id: str
    method: str
    path: str
    status_code: int
    duration_ms: int
    timestamp: float
    error_category: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "method": self.method,
            "path": self.path,
            "status_code": self.status_code,
            "duration_ms": self.duration_ms,
            "timestamp": self.timestamp,
            "error_category": self.error_category,
        }


def _percentile(values: List[float], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(0, min(len(ordered) - 1, math.ceil(percentile * len(ordered)) - 1))
    return round(ordered[rank], 2)


class ObservabilityStore:
    """Thread-safe bounded metric store for one process."""

    def __init__(self, max_entries: int = 500):
        self.max_entries = max_entries
        self._executions: Deque[ExecutionObservation] = deque(maxlen=max_entries)
        self._requests: Deque[RequestObservation] = deque(maxlen=max_entries)
        self._stage_durations: Dict[str, Deque[float]] = {}
        self._stage_failures: Counter[str] = Counter()
        self._provider_failures: Counter[str] = Counter()
        self._lock = threading.RLock()

    def start_execution(
        self, operation: str, *, metadata: Optional[Dict[str, Any]] = None
    ) -> ExecutionObservation:
        obs = ExecutionObservation(
            execution_id=new_id("exec"),
            operation=operation,
            started_at=time.time(),
            request_id=current_request_id(),
            metadata=metadata or {},
        )
        with self._lock:
            self._executions.append(obs)
        return obs

    def finish_execution(
        self,
        obs: ExecutionObservation,
        *,
        status: str = "succeeded",
        errors: Optional[Iterable[Dict[str, Any]]] = None,
    ) -> ExecutionObservation:
        obs.completed_at = time.time()
        obs.status = status
        if errors:
            obs.errors.extend(errors)
        return obs

    def record_stage(
        self,
        obs: Optional[ExecutionObservation],
        name: str,
        *,
        status: str,
        duration_ms: int,
        warnings: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        stage = StageObservation(
            name=name,
            status=status,
            duration_ms=duration_ms,
            warnings=warnings or [],
            metadata=metadata or {},
        )
        with self._lock:
            if obs is not None:
                obs.stages.append(stage)
            durations = self._stage_durations.setdefault(
                name, deque(maxlen=self.max_entries)
            )
            durations.append(float(duration_ms))
            if status in {"failed", "degraded", "timeout"}:
                self._stage_failures[name] += 1

    def record_request(self, obs: RequestObservation) -> None:
        with self._lock:
            self._requests.append(obs)

    def record_provider_failure(self, provider: str) -> None:
        with self._lock:
            self._provider_failures[provider] += 1

    def recent_executions(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._lock:
            return [e.to_dict() for e in list(self._executions)[-limit:][::-1]]

    def recent_requests(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            return [r.to_dict() for r in list(self._requests)[-limit:][::-1]]

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            requests = list(self._requests)
            executions = list(self._executions)
            durations = [r.duration_ms for r in requests]
            errors = [r for r in requests if r.status_code >= 400]
            stage_stats = {}
            for name, values in self._stage_durations.items():
                vals = list(values)
                stage_stats[name] = {
                    "count": len(vals),
                    "p50_ms": _percentile(vals, 0.50),
                    "p95_ms": _percentile(vals, 0.95),
                    "failures": self._stage_failures.get(name, 0),
                }
            completed = [e for e in executions if e.status != "running"]
            successful = [e for e in completed if e.status == "succeeded"]
            prompt_tokens = 0
            completion_tokens = 0
            estimated_cost = 0.0
            for execution in executions:
                usage = execution.metadata.get("llm_usage") or {}
                if not isinstance(usage, dict):
                    continue
                prompt_tokens += int(usage.get("prompt_tokens") or 0)
                completion_tokens += int(usage.get("completion_tokens") or 0)
                cost = usage.get("estimated_cost") or {}
                if isinstance(cost, dict):
                    estimated_cost += float(cost.get("estimated_usd") or 0.0)
            return {
                "requests": {
                    "total": len(requests),
                    "errors": len(errors),
                    "error_rate": round(len(errors) / max(len(requests), 1), 4),
                    "latency_p50_ms": _percentile(durations, 0.50),
                    "latency_p95_ms": _percentile(durations, 0.95),
                },
                "pipeline": {
                    "executions": len(executions),
                    "completed": len(completed),
                    "success_rate": round(
                        len(successful) / max(len(completed), 1), 4
                    ),
                    "stage_stats": stage_stats,
                },
                "llm": {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "estimated_cost_usd": round(estimated_cost, 6),
                },
                "provider_failures": dict(self._provider_failures),
                "recent_requests": [
                    r.to_dict() for r in list(self._requests)[-20:][::-1]
                ],
                "recent_executions": [
                    e.to_dict() for e in list(self._executions)[-20:][::-1]
                ],
            }

    def reset(self) -> None:
        """Test helper; not exposed over HTTP."""
        with self._lock:
            self._executions.clear()
            self._requests.clear()
            self._stage_durations.clear()
            self._stage_failures.clear()
            self._provider_failures.clear()


observability = ObservabilityStore()


def redact(value: Any) -> Any:
    """Recursively redact values that look like secrets.

    Retrieved legal text is never logged by the observation layer. Provider
    payloads that do reach a log record pass through here first.
    """
    secret_keys = {
        "api_key",
        "apikey",
        "authorization",
        "password",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "private_key",
    }
    if isinstance(value, dict):
        return {
            k: "***" if str(k).lower() in secret_keys else redact(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value