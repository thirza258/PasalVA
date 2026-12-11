"""ILR-Bench: reproducible Indonesian legal RAG evaluation.

Retrieval and answer quality are measured separately. Every run records the
dataset version, corpus version, model/pipeline configuration, code revision
and timestamp, and is persisted for side-by-side comparison and regression
checks.
"""

from __future__ import annotations

import json
import logging
import math
import os
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from core.config import get_settings

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


_UNSET = object()


class BenchmarkEvaluator:
    """Evaluates the Indonesian Legal Intelligence pipeline against ILR-Bench."""

    def __init__(
        self,
        benchmark_path: Optional[str] = None,
        legal_service: Any = _UNSET,
        runs_dir: Optional[Path] = None,
    ):
        settings = get_settings()
        self.settings = settings
        self.path = Path(benchmark_path or settings.LEGAL_BENCHMARK_PATH)
        if legal_service is _UNSET:
            from services.legal_intelligence_service import (
                get_legal_intelligence_service,
            )

            legal_service = get_legal_intelligence_service()
        self.legal_service = legal_service
        self.runs_dir = runs_dir or settings.data_path(settings.BENCHMARK_RUNS_DIR)

    def load_benchmark(self) -> Dict[str, Any]:
        if not self.path.exists():
            alt_path = (
                Path(__file__).resolve().parent.parent
                / "seed"
                / "data"
                / "indonesian_legal_benchmark.json"
            )
            if alt_path.exists():
                self.path = alt_path
            else:
                raise FileNotFoundError(f"Benchmark file not found at {self.path}")
        return json.loads(self.path.read_text(encoding="utf-8"))

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------
    def run_benchmark(
        self,
        max_samples: Optional[int] = None,
        *,
        persist: bool = True,
        baseline_run_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        started = _now()
        data = self.load_benchmark()
        samples = data.get("samples", [])
        if max_samples:
            samples = samples[:max_samples]
        if not samples:
            return {"status": "empty", "message": "No samples in benchmark"}

        sample_results: List[Dict[str, Any]] = []
        for sample in samples:
            try:
                result = self.legal_service.analyze_legal_question(
                    sample.get("question", ""),
                    as_of_date=sample.get("as_of_date"),
                )
            except Exception as exc:
                logger.exception("benchmark sample %s failed", sample.get("id"))
                result = {
                    "answer": "",
                    "sources": [],
                    "evidence": [],
                    "verification": {},
                    "citation_validation": {},
                    "guardrails": {"abstained": True},
                    "assessment": {"decision": "insufficient"},
                    "elapsed_ms": 0,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            sample_results.append(self._evaluate_sample(sample, result))

        metrics = self._aggregate(sample_results)
        category_metrics = self._aggregate_by_category(sample_results)
        retrieval_channels = self._evaluate_retrieval_channels(samples)
        corpus_version = getattr(self.legal_service, "corpus_version", lambda: None)()
        run = {
            "run_id": f"run_{uuid.uuid4().hex[:12]}",
            "benchmark_name": data.get("benchmark_name"),
            "dataset_version": data.get("version", "unknown"),
            "corpus_version": corpus_version,
            "status": "completed",
            "started_at": started,
            "finished_at": _now(),
            "git_commit": self._git_commit(),
            "configuration": self._configuration(),
            "total_samples": len(samples),
            "categories": sorted({s.get("category") for s in samples if s.get("category")}),
            "metrics": metrics,
            "category_metrics": category_metrics,
            "retrieval_channels": retrieval_channels,
            "sample_results": sample_results,
            "regression": self._check_regression(metrics, baseline_run_id),
        }
        if persist:
            self._persist(run)
        return run

    # ------------------------------------------------------------------
    # Independent retrieval-channel evaluation
    # ------------------------------------------------------------------
    def _evaluate_retrieval_channels(self, samples: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        """Measure dense, sparse, hybrid, hierarchical and graph retrieval separately.

        This is retrieval-only: no generation and no answer scoring. A channel
        that is unavailable is reported as skipped rather than scored as zero.
        """
        researcher = getattr(self.legal_service, "researcher", None)
        if researcher is None:
            return {"status": "unavailable"}
        channel_results: Dict[str, List[Dict[str, float]]] = {}

        def score_results(
            channel: str,
            expected_articles: Sequence[str],
            results: Sequence[Any],
        ) -> None:
            citations = [str(getattr(r, "citation", lambda: "")()).lower() for r in results]
            ranks = [
                idx
                for idx, citation in enumerate(citations, start=1)
                if any(exp in citation for exp in expected_articles)
            ]
            hits = sum(
                1
                for exp in expected_articles
                if any(exp in citation for citation in citations)
            )
            bucket = channel_results.setdefault(channel, [])
            bucket.append(
                {
                    "recall": hits / len(expected_articles) if expected_articles else 0.0,
                    "mrr": 1.0 / ranks[0] if ranks else 0.0,
                    "hit": 1.0 if ranks else 0.0,
                }
            )

        for sample in samples:
            query = sample.get("question", "")
            expected = [str(a).lower() for a in sample.get("expected_articles", [])]
            if not expected:
                continue
            pipeline = getattr(researcher, "pipeline", None)
            if pipeline is not None:
                for channel, service in (
                    ("dense", getattr(pipeline, "dense_rag_service", None)),
                    ("sparse", getattr(pipeline, "sparse_rag_service", None)),
                ):
                    if service is None:
                        continue
                    try:
                        score_results(channel, expected, service.retrieve(query, k=10))
                    except Exception:
                        continue
                try:
                    score_results(
                        "hybrid", expected, pipeline.retrieve(query, top_k=10, rerank=False)
                    )
                except Exception:
                    pass
            try:
                score_results(
                    "hierarchical", expected, researcher.hierarchical.search(query, top_k=10)
                )
            except Exception:
                pass
            try:
                from services.legal_agents import QueryAnalysis

                graph_payload = researcher.retrieve_graph(
                    query,
                    QueryAnalysis(main_question=query),
                    depth=2,
                )
                score_results("graph", expected, graph_payload.get("results", []))
            except Exception:
                pass

        return {
            channel: {
                "samples": len(rows),
                "recall_at_k": round(_mean([r["recall"] for r in rows]), 4),
                "mrr": round(_mean([r["mrr"] for r in rows]), 4),
                "hit_rate_at_k": round(_mean([r["hit"] for r in rows]), 4),
            }
            for channel, rows in channel_results.items()
            if rows
        }

    # ------------------------------------------------------------------
    # Per-sample metrics
    # ------------------------------------------------------------------
    def _evaluate_sample(self, sample: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
        question = sample.get("question", "")
        category = sample.get("category", "unknown")
        expected_articles = [str(a).lower() for a in sample.get("expected_articles", [])]
        expected_instruments = [str(i).lower() for i in sample.get("expected_instruments", [])]
        expected_keywords = [str(k).lower() for k in sample.get("gold_answers_keywords", [])]
        answer = str(result.get("answer", ""))
        answer_lower = answer.lower()
        sources = result.get("sources", []) or []
        evidence = result.get("evidence", []) or []
        citations = [
            str(s.get("citation", "")).lower() for s in sources
        ]
        titles = [str(s.get("title", "")).lower() for s in sources]
        retrieved_all = " ".join(citations + titles)

        ranks: List[int] = []
        for idx, citation in enumerate(citations, start=1):
            if any(exp in citation for exp in expected_articles):
                ranks.append(idx)
        reciprocal_rank = 1.0 / ranks[0] if ranks else 0.0
        hit = 1.0 if ranks else 0.0
        hit_articles = sum(1 for exp in expected_articles if exp in retrieved_all)
        recall = hit_articles / len(expected_articles) if expected_articles else (
            1.0 if result.get("guardrails", {}).get("abstained") else 0.0
        )
        precision = hit_articles / max(len(sources), 1) if expected_articles else recall
        ndcg = self._ndcg(ranks, len(expected_articles) or 5)
        instrument_hits = sum(
            1 for exp in expected_instruments if exp in retrieved_all
        )
        instrument_recall = (
            instrument_hits / len(expected_instruments)
            if expected_instruments
            else recall
        )

        citation_report = result.get("citation_validation") or {}
        citation_precision = float(citation_report.get("citation_precision", 0.0) or 0.0)
        citation_recall = float(citation_report.get("citation_recall", 0.0) or 0.0)
        unsupported_claims = 1.0 - citation_precision if citation_report else 0.0

        keyword_hits = sum(1 for kw in expected_keywords if kw in answer_lower)
        keyword_coverage = keyword_hits / max(len(expected_keywords), 1)
        abstained = bool((result.get("guardrails") or {}).get("abstained"))
        expects_abstention = category == "insufficient_evidence" or not expected_articles
        abstention_correct = abstained if expects_abstention else not abstained

        temporal_state = (result.get("temporal_verification") or {}).get("status")
        temporal_hit: Optional[bool] = None
        if category == "temporal_validity":
            expected_state = str(sample.get("temporal_relevance", "")).lower()
            temporal_hit = (
                temporal_state in {"outdated_warning", "unverified"}
                or "dicabut" in answer_lower
                or "tidak berlaku" in answer_lower
                or expected_state in answer_lower
            )

        conflict_detected: Optional[bool] = None
        if category == "legal_conflict":
            assessment = result.get("assessment") or {}
            conflict_detected = (
                assessment.get("decision") == "conflicting"
                or bool((result.get("verification") or {}).get("source_conflicts"))
                or "lex posterior" in answer_lower
                or "konflik" in answer_lower
                or "bertentangan" in answer_lower
            )

        citation_faithfulness = 1.0 if citation_report.get("valid") else 0.0
        evidence_coverage = float(
            (result.get("verification") or {}).get("coverage", 0.0) or 0.0
        )

        channel_breakdown: Dict[str, Dict[str, Any]] = {}
        for item in evidence:
            channel = str(item.get("retrieval_channel") or "unknown").split("+")[0]
            bucket = channel_breakdown.setdefault(
                channel, {"retrieved": 0, "expected_hits": 0}
            )
            bucket["retrieved"] += 1
            haystack = f"{item.get('citation', '')} {item.get('title', '')}".lower()
            if any(exp in haystack for exp in expected_articles):
                bucket["expected_hits"] += 1

        return {
            "id": sample.get("id"),
            "category": category,
            "question": question,
            "expected_instruments": expected_instruments,
            "expected_articles": expected_articles,
            "retrieved_citations": citations[:12],
            "metrics": {
                "recall_at_k": round(recall, 4),
                "precision_at_k": round(precision, 4),
                "mrr": round(reciprocal_rank, 4),
                "ndcg_at_k": round(ndcg, 4),
                "hit_rate_at_k": round(hit, 4),
                "instrument_recall": round(instrument_recall, 4),
                "answer_relevance": round(keyword_coverage, 4),
                "faithfulness": round(citation_faithfulness, 4),
                "citation_precision": round(citation_precision, 4),
                "citation_recall": round(citation_recall, 4),
                "evidence_coverage": round(evidence_coverage, 4),
                "unsupported_claim_rate": round(unsupported_claims, 4),
                "abstention_accuracy": round(1.0 if abstention_correct else 0.0, 4),
                "temporal_validity_accuracy": (
                    round(1.0 if temporal_hit else 0.0, 4)
                    if temporal_hit is not None
                    else None
                ),
                "conflict_detection_accuracy": (
                    round(1.0 if conflict_detected else 0.0, 4)
                    if conflict_detected is not None
                    else None
                ),
            },
            "abstained": abstained,
            "expects_abstention": expects_abstention,
            "temporal_state": temporal_state,
            "channels": channel_breakdown,
            "elapsed_ms": result.get("elapsed_ms", 0),
            "error": result.get("error"),
        }

    @staticmethod
    def _ndcg(ranks: Sequence[int], k: int) -> float:
        if not ranks:
            return 0.0
        dcg = sum(1.0 / math.log2(rank + 1) for rank in ranks if rank <= k)
        ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(k, len(ranks)) + 1))
        return dcg / ideal if ideal else 0.0

    # ------------------------------------------------------------------
    # Aggregation
    # ------------------------------------------------------------------
    def _aggregate(self, results: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        def values(key: str) -> List[float]:
            out = []
            for result in results:
                value = result.get("metrics", {}).get(key)
                if value is not None:
                    out.append(float(value))
            return out

        channel_totals: Dict[str, Dict[str, int]] = {}
        for result in results:
            for channel, data in (result.get("channels") or {}).items():
                bucket = channel_totals.setdefault(
                    channel, {"retrieved": 0, "expected_hits": 0}
                )
                bucket["retrieved"] += data["retrieved"]
                bucket["expected_hits"] += data["expected_hits"]
        channel_breakdown = {
            channel: {
                **data,
                "hit_rate": round(
                    data["expected_hits"] / max(data["retrieved"], 1), 4
                ),
            }
            for channel, data in channel_totals.items()
        }

        return {
            # Retrieval
            "recall_at_k": round(_mean(values("recall_at_k")), 4),
            "precision_at_k": round(_mean(values("precision_at_k")), 4),
            "mrr": round(_mean(values("mrr")), 4),
            "ndcg_at_k": round(_mean(values("ndcg_at_k")), 4),
            "hit_rate_at_k": round(_mean(values("hit_rate_at_k")), 4),
            "instrument_recall": round(_mean(values("instrument_recall")), 4),
            # Answer / evidence
            "faithfulness": round(_mean(values("faithfulness")), 4),
            "citation_precision": round(_mean(values("citation_precision")), 4),
            "citation_recall": round(_mean(values("citation_recall")), 4),
            "answer_relevance": round(_mean(values("answer_relevance")), 4),
            "evidence_coverage": round(_mean(values("evidence_coverage")), 4),
            "unsupported_claim_rate": round(_mean(values("unsupported_claim_rate")), 4),
            "abstention_accuracy": round(_mean(values("abstention_accuracy")), 4),
            "temporal_validity_accuracy": round(
                _mean(values("temporal_validity_accuracy")), 4
            ),
            "conflict_detection_accuracy": round(
                _mean(values("conflict_detection_accuracy")), 4
            ),
            # Legacy aliases retained for clients of v1.
            "citation_faithfulness": round(_mean(values("faithfulness")), 4),
            # Diagnostics
            "retrieval_channel_breakdown": channel_breakdown,
            "samples_with_errors": sum(1 for r in results if r.get("error")),
        }

    def _aggregate_by_category(
        self, results: Sequence[Dict[str, Any]]
    ) -> Dict[str, Any]:
        categories = sorted({r.get("category", "unknown") for r in results})
        output = {}
        for category in categories:
            subset = [r for r in results if r.get("category") == category]
            metrics = self._aggregate(subset)
            output[category] = {
                key: metrics[key]
                for key in (
                    "recall_at_k",
                    "mrr",
                    "ndcg_at_k",
                    "hit_rate_at_k",
                    "faithfulness",
                    "citation_precision",
                    "abstention_accuracy",
                    "temporal_validity_accuracy",
                    "conflict_detection_accuracy",
                )
            }
        return output

    # ------------------------------------------------------------------
    # Persistence / comparison / regression
    # ------------------------------------------------------------------
    def _configuration(self) -> Dict[str, Any]:
        settings = self.settings
        return {
            "llm_provider": settings.LLM_PROVIDER,
            "llm_model": settings.OPENROUTER_MODEL
            if settings.LLM_PROVIDER == "openrouter"
            else settings.LLM_MODEL,
            "embedding_model": settings.DENSE_EMBEDDING_MODEL,
            "reranker_model": settings.RERANKER_MODEL,
            "fusion_mode": settings.FUSION_MODE,
            "rrf_k": settings.RRF_K,
            "top_k": settings.TOP_K,
            "candidate_k": settings.CANDIDATE_K,
            "crag_thresholds": {
                "upper": settings.upper_threshold,
                "lower": settings.lower_threshold,
                "sufficient_coverage": settings.CRAG_SUFFICIENT_COVERAGE,
            },
            "pipeline": [
                spec["stage"]
                for spec in __import__("core.pipeline", fromlist=["stage_plan"]).stage_plan()
            ],
        }

    @staticmethod
    def _git_commit() -> Optional[str]:
        try:
            return subprocess.check_output(
                ["git", "rev-parse", "HEAD"],
                cwd=Path(__file__).resolve().parent.parent.parent,
                stderr=subprocess.DEVNULL,
                timeout=3,
            ).decode().strip()[:40]
        except Exception:
            return None

    def _persist(self, run: Dict[str, Any]) -> None:
        try:
            self.runs_dir.mkdir(parents=True, exist_ok=True)
            path = self.runs_dir / f"{run['run_id']}.json"
            tmp = path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            os.replace(tmp, path)
        except Exception as exc:
            logger.warning("benchmark run persistence skipped: %s", exc)

    def list_runs(self, limit: int = 20) -> List[Dict[str, Any]]:
        if not self.runs_dir.exists():
            return []
        runs = []
        candidates = []
        for path in self.runs_dir.glob("*.json"):
            try:
                candidate = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            candidates.append(candidate)
        candidates.sort(
            key=lambda run: run.get("finished_at") or run.get("started_at") or "",
            reverse=True,
        )
        for run in candidates[: max(limit, 1)]:
            runs.append(
                {
                    "run_id": run.get("run_id"),
                    "benchmark_name": run.get("benchmark_name"),
                    "dataset_version": run.get("dataset_version"),
                    "corpus_version": run.get("corpus_version"),
                    "git_commit": run.get("git_commit"),
                    "started_at": run.get("started_at"),
                    "finished_at": run.get("finished_at"),
                    "total_samples": run.get("total_samples"),
                    "metrics": run.get("metrics"),
                    "category_metrics": run.get("category_metrics"),
                }
            )
        return runs[:limit]

    def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        path = self.runs_dir / f"{run_id}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def compare_runs(self, left_id: str, right_id: str) -> Optional[Dict[str, Any]]:
        left = self.get_run(left_id)
        right = self.get_run(right_id)
        if not left or not right:
            return None
        deltas = {}
        for key, value in (left.get("metrics") or {}).items():
            other = (right.get("metrics") or {}).get(key)
            if isinstance(value, (int, float)) and isinstance(other, (int, float)):
                deltas[key] = round(other - value, 4)
        return {
            "left": {
                "run_id": left.get("run_id"),
                "dataset_version": left.get("dataset_version"),
                "corpus_version": left.get("corpus_version"),
                "configuration": left.get("configuration"),
                "metrics": left.get("metrics"),
            },
            "right": {
                "run_id": right.get("run_id"),
                "dataset_version": right.get("dataset_version"),
                "corpus_version": right.get("corpus_version"),
                "configuration": right.get("configuration"),
                "metrics": right.get("metrics"),
            },
            "metric_deltas": deltas,
        }

    def _check_regression(
        self, metrics: Dict[str, Any], baseline_run_id: Optional[str]
    ) -> Dict[str, Any]:
        thresholds = self.settings.benchmark_regression_thresholds or {
            "recall_at_k": 0.05,
            "mrr": 0.05,
            "citation_precision": 0.05,
            "abstention_accuracy": 0.05,
        }
        baseline = None
        if baseline_run_id:
            baseline = self.get_run(baseline_run_id)
        if baseline is None:
            runs = self.list_runs(limit=1)
            baseline = self.get_run(runs[0]["run_id"]) if runs else None
        if not baseline:
            return {"status": "no_baseline", "thresholds": thresholds}
        regressions = []
        for metric, threshold in thresholds.items():
            prior = (baseline.get("metrics") or {}).get(metric)
            current = metrics.get(metric)
            if isinstance(prior, (int, float)) and isinstance(current, (int, float)):
                if prior - current > threshold:
                    regressions.append(
                        {
                            "metric": metric,
                            "baseline": prior,
                            "current": current,
                            "delta": round(current - prior, 4),
                            "threshold": threshold,
                        }
                    )
        return {
            "status": "regressed" if regressions else "passed",
            "baseline_run_id": baseline.get("run_id"),
            "thresholds": thresholds,
            "regressions": regressions,
        }