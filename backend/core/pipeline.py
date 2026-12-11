"""Typed, observable research-pipeline contracts.

The legal pipeline is assembled from ten named stages. Each stage receives the
same validated envelope and returns the same validated envelope, so one stage
can be retried, timed out, tested or replaced without changing orchestration.

Private chain-of-thought is *not* part of the envelope. ``summary`` is a short
operator-facing description, while ``data`` carries structured artefacts such
as evidence identifiers and verification outcomes.
"""

from __future__ import annotations

import concurrent.futures
import dataclasses
import time
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Sequence

from pydantic import BaseModel, Field

from core.observability import ExecutionObservation, observability
from core.reliability import FallbackRecord, PasalVAError, RetryPolicy, StageTimeoutError, call_with_retry


def _trace_safe(value: Any, depth: int = 0) -> Any:
    """Convert stage artefacts into JSON-safe, bounded trace data.

    Stage objects such as QueryAnalysis stay in memory for the next stage; the
    trace never serialises model instances or private model prompts.
    """
    if depth > 5:
        return "<truncated>"
    if value is None or isinstance(value, (str, int, float, bool)):
        return value[:2000] if isinstance(value, str) else value
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, BaseModel):
        return _trace_safe(value.model_dump(), depth + 1)
    if dataclasses.is_dataclass(value):
        return _trace_safe(dataclasses.asdict(value), depth + 1)
    if isinstance(value, dict):
        return {
            str(k): _trace_safe(v, depth + 1)
            for k, v in list(value.items())[:80]
        }
    if isinstance(value, (list, tuple, set)):
        return [_trace_safe(v, depth + 1) for v in list(value)[:80]]
    return f"<{type(value).__name__}>"


class StageName(str, Enum):
    QUERY_UNDERSTANDING = "query_understanding"
    ISSUE_DECOMPOSITION = "issue_decomposition"
    RESEARCH_PLANNING = "research_planning"
    HYBRID_RETRIEVAL = "hybrid_retrieval"
    HIERARCHICAL_RETRIEVAL = "hierarchical_retrieval"
    GRAPH_EXPANSION = "graph_expansion"
    EVIDENCE_FUSION = "evidence_fusion"
    LEGAL_VALIDITY = "legal_validity"
    MULTI_AGENT_REVIEW = "multi_agent_review"
    ANSWER_SYNTHESIS = "answer_synthesis"


STAGE_LABELS: Dict[str, str] = {
    StageName.QUERY_UNDERSTANDING.value: "Pemahaman Pertanyaan",
    StageName.ISSUE_DECOMPOSITION.value: "Dekomposisi Isu Hukum",
    StageName.RESEARCH_PLANNING.value: "Perencanaan Riset",
    StageName.HYBRID_RETRIEVAL.value: "Retrieval Hibrida",
    StageName.HIERARCHICAL_RETRIEVAL.value: "Retrieval Hierarkis",
    StageName.GRAPH_EXPANSION.value: "Ekspansi Graf Pengetahuan",
    StageName.EVIDENCE_FUSION.value: "Fusion & Reranking Bukti",
    StageName.LEGAL_VALIDITY.value: "Verifikasi Keabsahan Hukum",
    StageName.MULTI_AGENT_REVIEW.value: "Tinjauan Multi-Agen",
    StageName.ANSWER_SYNTHESIS.value: "Sintesis Jawaban",
}


class ResearchDepth(str, Enum):
    QUICK = "quick"
    STANDARD = "standard"
    COMPREHENSIVE = "comprehensive"


class ResearchRequest(BaseModel):
    """Validated public research request."""

    query: str = Field(..., min_length=4, max_length=4000)
    as_of_date: Optional[str] = None
    jurisdiction: str = Field(default="Indonesia", min_length=2, max_length=64)
    domains: List[str] = Field(default_factory=list)
    depth: ResearchDepth = ResearchDepth.STANDARD
    restricted_sources: List[str] = Field(default_factory=list)
    history: List[Dict[str, str]] = Field(default_factory=list)

    def budget(self) -> "ResearchBudget":
        if self.depth == ResearchDepth.QUICK:
            return ResearchBudget(top_k=4, max_subtasks=2, graph_depth=1, parallel=2)
        if self.depth == ResearchDepth.COMPREHENSIVE:
            return ResearchBudget(top_k=14, max_subtasks=6, graph_depth=3, parallel=4)
        return ResearchBudget(top_k=8, max_subtasks=4, graph_depth=2, parallel=4)


class ResearchBudget(BaseModel):
    top_k: int
    max_subtasks: int
    graph_depth: int
    parallel: int


class StageStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    DEGRADED = "degraded"
    FAILED = "failed"
    TIMEOUT = "timeout"
    SKIPPED = "skipped"


class StageInput(BaseModel):
    """Common, validated input envelope for every pipeline stage."""

    stage: StageName
    execution_id: str
    query: str
    as_of_date: str
    depth: ResearchDepth = ResearchDepth.STANDARD
    context: Dict[str, Any] = Field(default_factory=dict)


class StageOutput(BaseModel):
    """Common, validated output envelope for every pipeline stage."""

    stage: StageName
    status: StageStatus
    summary: str = ""
    evidence_count: int = 0
    duration_ms: int = 0
    retry_count: int = 0
    warnings: List[str] = Field(default_factory=list)
    fallbacks: List[Dict[str, Any]] = Field(default_factory=list)
    data: Dict[str, Any] = Field(default_factory=dict)


class StageSpec(BaseModel):
    name: StageName
    label: str
    timeout_s: float = 45.0
    max_attempts: int = 1
    critical: bool = True
    input_schema: str = "StageInput"
    output_schema: str = "StageOutput"


STAGE_SPECS: List[StageSpec] = [
    StageSpec(
        name=StageName.QUERY_UNDERSTANDING,
        label=STAGE_LABELS[StageName.QUERY_UNDERSTANDING.value],
        timeout_s=25,
        max_attempts=2,
    ),
    StageSpec(
        name=StageName.ISSUE_DECOMPOSITION,
        label=STAGE_LABELS[StageName.ISSUE_DECOMPOSITION.value],
        timeout_s=20,
        max_attempts=1,
    ),
    StageSpec(
        name=StageName.RESEARCH_PLANNING,
        label=STAGE_LABELS[StageName.RESEARCH_PLANNING.value],
        timeout_s=25,
        max_attempts=2,
    ),
    StageSpec(
        name=StageName.HYBRID_RETRIEVAL,
        label=STAGE_LABELS[StageName.HYBRID_RETRIEVAL.value],
        timeout_s=30,
        max_attempts=2,
        critical=False,
    ),
    StageSpec(
        name=StageName.HIERARCHICAL_RETRIEVAL,
        label=STAGE_LABELS[StageName.HIERARCHICAL_RETRIEVAL.value],
        timeout_s=20,
        max_attempts=2,
        critical=False,
    ),
    StageSpec(
        name=StageName.GRAPH_EXPANSION,
        label=STAGE_LABELS[StageName.GRAPH_EXPANSION.value],
        timeout_s=15,
        max_attempts=1,
        critical=False,
    ),
    StageSpec(
        name=StageName.EVIDENCE_FUSION,
        label=STAGE_LABELS[StageName.EVIDENCE_FUSION.value],
        timeout_s=35,
        max_attempts=2,
        critical=False,
    ),
    StageSpec(
        name=StageName.LEGAL_VALIDITY,
        label=STAGE_LABELS[StageName.LEGAL_VALIDITY.value],
        timeout_s=25,
        max_attempts=1,
    ),
    StageSpec(
        name=StageName.MULTI_AGENT_REVIEW,
        label=STAGE_LABELS[StageName.MULTI_AGENT_REVIEW.value],
        timeout_s=30,
        max_attempts=1,
    ),
    StageSpec(
        name=StageName.ANSWER_SYNTHESIS,
        label=STAGE_LABELS[StageName.ANSWER_SYNTHESIS.value],
        timeout_s=60,
        max_attempts=2,
    ),
]

STAGE_SPEC_BY_NAME = {spec.name: spec for spec in STAGE_SPECS}

StageCallable = Callable[[StageInput], StageOutput | Dict[str, Any]]
FallbackCallable = Callable[[StageInput, BaseException], StageOutput | Dict[str, Any]]


class PipelineTrace:
    """Mutable per-execution trace of all ten stages."""

    def __init__(self, execution_id: str):
        self.execution_id = execution_id
        self.stages: Dict[str, StageOutput] = {}
        self.fallbacks: List[FallbackRecord] = []
        self.started_at = time.perf_counter()

    def record(self, output: StageOutput) -> StageOutput:
        self.stages[output.stage.value] = output
        for fallback in output.fallbacks:
            self.fallbacks.append(
                FallbackRecord(
                    stage=output.stage.value,
                    category=fallback.get("category", "degraded"),
                    message=fallback.get("message", ""),
                    fallback=fallback.get("fallback", ""),
                    metadata=fallback.get("metadata", {}),
                )
            )
        return output

    def timeline(self) -> List[Dict[str, Any]]:
        timeline: List[Dict[str, Any]] = []
        for spec in STAGE_SPECS:
            output = self.stages.get(spec.name.value)
            timeline.append(
                {
                    "stage": spec.name.value,
                    "label": spec.label,
                    "status": output.status.value if output else StageStatus.PENDING.value,
                    "summary": output.summary if output else "",
                    "duration_ms": output.duration_ms if output else 0,
                    "evidence_count": output.evidence_count if output else 0,
                    "warnings": output.warnings if output else [],
                    "retry_count": output.retry_count if output else 0,
                    "critical": spec.critical,
                    "timeout_s": spec.timeout_s,
                    "data": _trace_safe(output.data) if output else {},
                }
            )
        return timeline

    def summary(self) -> Dict[str, Any]:
        return {
            "execution_id": self.execution_id,
            "elapsed_ms": int((time.perf_counter() - self.started_at) * 1000),
            "stages": self.timeline(),
            "fallbacks": [f.to_dict() for f in self.fallbacks],
        }


def _normalise_output(
    stage: StageName,
    value: StageOutput | Dict[str, Any],
    duration_ms: int,
    retry_count: int,
) -> StageOutput:
    if isinstance(value, StageOutput):
        value = value.model_copy(
            update={"duration_ms": duration_ms, "retry_count": retry_count}
        )
        return value
    if isinstance(value, dict):
        payload = {**value}
        payload.setdefault("stage", stage)
        payload.setdefault("status", StageStatus.SUCCEEDED)
        payload.setdefault("duration_ms", duration_ms)
        payload.setdefault("retry_count", retry_count)
        return StageOutput.model_validate(payload)
    raise TypeError(f"stage {stage.value} returned unsupported value {type(value)!r}")


def _invoke_with_timeout(
    fn: Callable[[], StageOutput | Dict[str, Any]], timeout_s: float
) -> StageOutput | Dict[str, Any]:
    if timeout_s <= 0:
        return fn()
    executor = concurrent.futures.ThreadPoolExecutor(
        max_workers=1, thread_name_prefix="pasalva-stage"
    )
    future = executor.submit(fn)
    try:
        return future.result(timeout=timeout_s)
    except concurrent.futures.TimeoutError as exc:
        future.cancel()
        raise StageTimeoutError(
            f"stage exceeded {timeout_s:.1f}s timeout", stage="pipeline"
        ) from exc
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def execute_stage(
    spec: StageSpec,
    stage_input: StageInput,
    fn: StageCallable,
    *,
    trace: Optional[PipelineTrace] = None,
    observation: Optional[ExecutionObservation] = None,
    fallback: Optional[FallbackCallable] = None,
    timeout_s: Optional[float] = None,
) -> StageOutput:
    """Run one stage with retry, timeout, degradation and observation.

    A critical stage re-raises its classified failure. A non-critical stage
    with a fallback returns ``degraded`` output and records the loss of
    guarantee; the caller always knows whether a fallback was used.
    """
    attempted = {"count": 0}
    started = time.perf_counter()
    policy = RetryPolicy(
        max_attempts=spec.max_attempts,
        base_delay_s=0.05,
        max_delay_s=0.5,
    )

    def invoke() -> StageOutput | Dict[str, Any]:
        attempted["count"] += 1
        return _invoke_with_timeout(
            lambda: fn(stage_input), timeout_s or spec.timeout_s
        )

    try:
        value = call_with_retry(invoke, policy=policy)
        duration = int((time.perf_counter() - started) * 1000)
        output = _normalise_output(
            spec.name, value, duration, max(attempted["count"] - 1, 0)
        )
    except BaseException as exc:
        duration = int((time.perf_counter() - started) * 1000)
        retry_count = max(attempted["count"] - 1, 0)
        if fallback is None or spec.critical:
            output = StageOutput(
                stage=spec.name,
                status=StageStatus.FAILED,
                summary=f"Tahap gagal: {type(exc).__name__}",
                duration_ms=duration,
                retry_count=retry_count,
                warnings=[str(exc)[:300]],
                data={
                    "error_category": getattr(
                        getattr(exc, "category", None), "value", "internal"
                    )
                },
            )
            if trace is not None:
                trace.record(output)
            if observation is not None:
                observability.record_stage(
                    observation,
                    spec.name.value,
                    status=output.status.value,
                    duration_ms=duration,
                    warnings=output.warnings,
                )
            raise
        try:
            fallback_value = fallback(stage_input, exc)
            output = _normalise_output(
                spec.name, fallback_value, duration, retry_count
            )
            if output.status == StageStatus.SUCCEEDED:
                output.status = StageStatus.DEGRADED
            output.fallbacks.append(
                {
                    "category": getattr(
                        getattr(exc, "category", None), "value", "internal"
                    ),
                    "message": str(exc)[:300],
                    "fallback": "explicit stage fallback",
                    "metadata": {"retry_count": retry_count},
                }
            )
        except BaseException:
            if trace is not None:
                failed = StageOutput(
                    stage=spec.name,
                    status=StageStatus.FAILED,
                    summary="Tahap dan fallback gagal",
                    duration_ms=duration,
                    retry_count=retry_count,
                )
                trace.record(failed)
            raise

    if trace is not None:
        trace.record(output)
    if observation is not None:
        observability.record_stage(
            observation,
            spec.name.value,
            status=output.status.value,
            duration_ms=output.duration_ms,
            warnings=output.warnings,
            metadata={
                "evidence_count": output.evidence_count,
                "llm_call": output.data.get("llm_call"),
                "fallbacks": output.fallbacks,
            },
        )
    return output


def stage_plan() -> List[Dict[str, Any]]:
    """Machine-readable stage contract, exposed by the monitoring endpoint."""
    return [
        {
            "stage": spec.name.value,
            "label": spec.label,
            "timeout_s": spec.timeout_s,
            "max_attempts": spec.max_attempts,
            "critical": spec.critical,
            "input_schema": spec.input_schema,
            "output_schema": spec.output_schema,
        }
        for spec in STAGE_SPECS
    ]