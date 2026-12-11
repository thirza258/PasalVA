"""Indonesian Legal Intelligence Orchestrator.

The executable pipeline is assembled from ten observable stages:

1. Legal Query Understanding
2. Legal Issue Decomposition
3. Research Planning
4. Hybrid Retrieval
5. Hierarchical Retrieval
6. Knowledge Graph Expansion
7. Evidence Fusion and Reranking
8. Legal Validity Verification
9. Multi-Agent Review
10. Final Answer Synthesis

Each stage has a validated input/output envelope, a timeout and an explicit
fallback policy. Private chain-of-thought is never returned; only stage
summaries, evidence identifiers and verification outcomes are exposed.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import date
from typing import Any, Dict, List, Optional, Sequence

from core.config import get_settings
from core.observability import observability
from core.pipeline import (
    ResearchDepth,
    STAGE_SPEC_BY_NAME,
    StageInput,
    StageName,
    StageOutput,
    StageStatus,
    PipelineTrace,
    execute_stage,
)
from services.answer_guardrails import LegalAnswerGuardrails
from services.citation_validator import FinalCitationValidator
from services.evidence_assessment import EvidenceAssessment, LegalEvidenceAssessor
from services.evidence_verification import EvidenceVerificationReport, LegalEvidenceVerifier
from services.hierarchical_retriever import HierarchicalLegalStore, get_hierarchical_store
from services.legal_agents import (
    AdjudicatorAgent,
    AuditorAgent,
    QueryAnalysis,
    QueryUnderstandingAgent,
    ResearcherAgent,
    ResearchPlan,
    ResearchPlannerAgent,
    StructuredLegalAnswer,
)
from services.legal_graph import LegalKnowledgeGraph, get_legal_graph
from services.openrouter_client import OpenRouterClient
from services.pipeline_service import HybridRAGPipeline
from services.rag_service import RetrievalResult
from services.temporal_verification import TemporalReport, TemporalVerificationAgent

logger = logging.getLogger(__name__)


def _stage_input(
    stage: StageName,
    execution_id: str,
    query: str,
    as_of_date: str,
    depth: ResearchDepth,
    context: Optional[Dict[str, Any]] = None,
) -> StageInput:
    return StageInput(
        stage=stage,
        execution_id=execution_id,
        query=query,
        as_of_date=as_of_date,
        depth=depth,
        context=context or {},
    )


def _stage_output(
    stage: StageName,
    summary: str,
    *,
    evidence_count: int = 0,
    warnings: Optional[List[str]] = None,
    data: Optional[Dict[str, Any]] = None,
) -> StageOutput:
    return StageOutput(
        stage=stage,
        status=StageStatus.SUCCEEDED,
        summary=summary,
        evidence_count=evidence_count,
        warnings=warnings or [],
        data=data or {},
    )


class LegalIntelligenceService:
    """Master orchestrator for PasalVA Legal Intelligence."""

    def __init__(
        self,
        llm_client: Optional[OpenRouterClient] = None,
        hybrid_pipeline: Optional[HybridRAGPipeline] = None,
        hierarchical_store: Optional[HierarchicalLegalStore] = None,
        graph: Optional[LegalKnowledgeGraph] = None,
        verifier: Optional[LegalEvidenceVerifier] = None,
        temporal_verifier: Optional[TemporalVerificationAgent] = None,
        guardrails: Optional[LegalAnswerGuardrails] = None,
    ):
        settings = get_settings()
        self.settings = settings
        self.llm_client = llm_client or OpenRouterClient()
        self.graph = graph or get_legal_graph()
        self.hierarchical_store = hierarchical_store or get_hierarchical_store()
        self.hybrid_pipeline = hybrid_pipeline
        self.verifier = verifier or LegalEvidenceVerifier(graph=self.graph)
        self.temporal_verifier = temporal_verifier or TemporalVerificationAgent(
            graph=self.graph
        )
        self.assessor = LegalEvidenceAssessor(graph=self.graph)
        self.guardrails = guardrails or LegalAnswerGuardrails()
        self.citation_validator = FinalCitationValidator(
            graph=self.graph, document_catalog=self.hierarchical_store.snapshot_nodes()
        )

        # Role-specific model configuration. A blank role setting falls back to
        # the shared default provider; local/mock providers use one client.
        self.query_client = self._role_client("OPENROUTER_PLANNER_MODEL")
        self.planner_client = self._role_client("OPENROUTER_RESEARCHER_MODEL")
        self.adjudicator_client = self._role_client("OPENROUTER_ADJUDICATOR_MODEL")

        # Initialize specialized agents.
        self.query_analyzer = QueryUnderstandingAgent(self.query_client)
        self.planner = ResearchPlannerAgent(self.planner_client)
        self.researcher = ResearcherAgent(
            hybrid_pipeline=self.hybrid_pipeline,
            hierarchical_store=self.hierarchical_store,
            graph=self.graph,
        )
        self.auditor = AuditorAgent(verifier=self.verifier)
        self.adjudicator = AdjudicatorAgent(self.adjudicator_client)

    def _role_client(self, setting_name: str) -> OpenRouterClient:
        model_setting = str(getattr(self.settings, setting_name, "") or "").strip()
        if (
            model_setting
            and self.settings.LLM_PROVIDER in {"openrouter", "openai_compatible"}
        ):
            return OpenRouterClient(default_model=model_setting)
        return self.llm_client

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------
    def analyze_legal_question(
        self,
        query: str,
        conversation_history: Optional[Sequence[Dict[str, str]]] = None,
        *,
        as_of_date: Optional[str] = None,
        research_depth: str = "standard",
        jurisdiction: str = "Indonesia",
        domains: Optional[Sequence[str]] = None,
        source_restrictions: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Execute the end-to-end multi-agent legal research pipeline."""
        started_at = time.perf_counter()
        research_date = self._validate_date(as_of_date)
        try:
            depth = ResearchDepth(research_depth)
        except ValueError:
            depth = ResearchDepth.STANDARD
        budget = self._budget(depth)
        query = (query or "").strip()

        observation = observability.start_execution(
            "legal.analyze",
            metadata={"depth": depth.value, "jurisdiction": jurisdiction},
        )
        trace = PipelineTrace(observation.execution_id)

        if not query:
            observation.metadata["empty_query"] = True
            observability.finish_execution(observation, status="failed")
            return self._empty_response(query, research_date, trace)

        # -- Stage 1: Query understanding --------------------------------
        q_input = _stage_input(
            StageName.QUERY_UNDERSTANDING,
            trace.execution_id,
            query,
            research_date,
            depth,
        )
        q_stage = execute_stage(
            STAGE_SPEC_BY_NAME[StageName.QUERY_UNDERSTANDING],
            q_input,
            lambda _inp: self._run_query_understanding(
                query, conversation_history, research_date, jurisdiction, domains
            ),
            trace=trace,
            observation=observation,
        )
        analysis: QueryAnalysis = q_stage.data["analysis"]

        # -- Stage 2: Issue decomposition --------------------------------
        issue_stage = execute_stage(
            STAGE_SPEC_BY_NAME[StageName.ISSUE_DECOMPOSITION],
            _stage_input(
                StageName.ISSUE_DECOMPOSITION,
                trace.execution_id,
                query,
                research_date,
                depth,
                q_stage.data,
            ),
            lambda _inp: self._run_issue_decomposition(analysis),
            trace=trace,
            observation=observation,
        )
        issues = issue_stage.data.get("legal_issues", [])

        # -- Stage 3: Research planning ----------------------------------
        plan_stage = execute_stage(
            STAGE_SPEC_BY_NAME[StageName.RESEARCH_PLANNING],
            _stage_input(
                StageName.RESEARCH_PLANNING,
                trace.execution_id,
                query,
                research_date,
                depth,
                issue_stage.data,
            ),
            lambda _inp: self._run_planning(
                query,
                analysis,
                depth,
                source_restrictions,
            ),
            trace=trace,
            observation=observation,
        )
        plan: ResearchPlan = plan_stage.data["plan"]

        # -- Stage 4: Hybrid retrieval -----------------------------------
        hybrid_stage = execute_stage(
            STAGE_SPEC_BY_NAME[StageName.HYBRID_RETRIEVAL],
            _stage_input(
                StageName.HYBRID_RETRIEVAL,
                trace.execution_id,
                query,
                research_date,
                depth,
                {"plan": plan.model_dump()},
            ),
            lambda _inp: self._run_hybrid(query, budget["top_k"]),
            trace=trace,
            observation=observation,
            fallback=lambda _inp, exc: _stage_output(
                StageName.HYBRID_RETRIEVAL,
                "Retrieval hibrida tidak tersedia; jalur lain tetap digunakan.",
                warnings=[str(exc)[:200]],
                data={"results": [], "diagnostics": {"status": "degraded"}},
            ),
        )
        hybrid_results: List[RetrievalResult] = hybrid_stage.data.get("results", [])

        # -- Stage 5: Hierarchical retrieval -----------------------------
        hier_stage = execute_stage(
            STAGE_SPEC_BY_NAME[StageName.HIERARCHICAL_RETRIEVAL],
            _stage_input(
                StageName.HIERARCHICAL_RETRIEVAL,
                trace.execution_id,
                query,
                research_date,
                depth,
                {"plan": plan.model_dump()},
            ),
            lambda _inp: self._run_hierarchical(query, plan, budget),
            trace=trace,
            observation=observation,
            fallback=lambda _inp, exc: _stage_output(
                StageName.HIERARCHICAL_RETRIEVAL,
                "Retrieval hierarkis gagal; bukti datar digunakan.",
                warnings=[str(exc)[:200]],
                data={"results": []},
            ),
        )
        hierarchical_results: List[RetrievalResult] = hier_stage.data.get(
            "results", []
        )

        # -- Stage 6: Knowledge graph expansion --------------------------
        graph_stage = execute_stage(
            STAGE_SPEC_BY_NAME[StageName.GRAPH_EXPANSION],
            _stage_input(
                StageName.GRAPH_EXPANSION,
                trace.execution_id,
                query,
                research_date,
                depth,
                {"analysis": analysis.model_dump()},
            ),
            lambda _inp: self._run_graph(
                query, analysis, budget, source_restrictions
            ),
            trace=trace,
            observation=observation,
            fallback=lambda _inp, exc: _stage_output(
                StageName.GRAPH_EXPANSION,
                "Ekspansi graf tidak tersedia; retrieval teks tetap berjalan.",
                warnings=[str(exc)[:200]],
                data={"results": []},
            ),
        )
        graph_results: List[RetrievalResult] = graph_stage.data.get("results", [])

        # -- Stage 7: Evidence fusion and reranking ----------------------
        fusion_stage = execute_stage(
            STAGE_SPEC_BY_NAME[StageName.EVIDENCE_FUSION],
            _stage_input(
                StageName.EVIDENCE_FUSION,
                trace.execution_id,
                query,
                research_date,
                depth,
            ),
            lambda _inp: self._run_fusion(
                query,
                hybrid_results
                + hierarchical_results
                + graph_results,
                budget,
                source_restrictions,
            ),
            trace=trace,
            observation=observation,
            fallback=lambda _inp, exc: _stage_output(
                StageName.EVIDENCE_FUSION,
                "Reranker gagal; urutan fusion dipertahankan dan dicatat.",
                warnings=["Reranking tidak tersedia."],
                data={
                    "results": hybrid_results
                    + hierarchical_results
                    + graph_results,
                    "reranked": False,
                    "fallback": "rrf_order",
                },
            ),
        )
        evidence: List[RetrievalResult] = fusion_stage.data.get("results", [])
        evidence = self._restrict_sources(evidence, source_restrictions)
        llm_fallbacks: List[Dict[str, Any]] = []

        def capture_llm_metadata(stage_output: StageOutput, stage_label: str) -> None:
            """Record provider fallbacks instead of silently downgrading."""
            metadata = dict(stage_output.data.get("llm_call") or {})
            if not metadata:
                return
            if metadata.get("fallback"):
                entry = {"stage": stage_label, **metadata}
                llm_fallbacks.append(entry)
                warning = (
                    f"Provider {stage_label} menggunakan fallback "
                    f"({metadata.get('fallback')}); verifikasi tetap dijalankan."
                )
                if warning not in stage_output.warnings:
                    stage_output.warnings.append(warning)

        capture_llm_metadata(q_stage, "query_understanding")
        capture_llm_metadata(plan_stage, "research_planning")

        # -- Stage 8: Legal validity (temporal) --------------------------
        temporal_stage = execute_stage(
            STAGE_SPEC_BY_NAME[StageName.LEGAL_VALIDITY],
            _stage_input(
                StageName.LEGAL_VALIDITY,
                trace.execution_id,
                query,
                research_date,
                depth,
                {"evidence_count": len(evidence)},
            ),
            lambda _inp: self._run_temporal(evidence, research_date),
            trace=trace,
            observation=observation,
            fallback=lambda _inp, exc: _stage_output(
                StageName.LEGAL_VALIDITY,
                "Verifikasi temporal gagal; seluruh bukti ditandai belum terverifikasi.",
                warnings=[str(exc)[:200]],
                data={
                    "temporal": TemporalReport(
                        as_of_date=research_date,
                        status="unverified",
                        checked=len(evidence),
                        currently_in_force=0,
                        outdated=0,
                        future_effective=0,
                        revoked=0,
                        warnings=["Verifikasi temporal tidak tersedia."],
                    )
                },
            ),
        )
        temporal: TemporalReport = temporal_stage.data["temporal"]
        temporal_by_doc = {item.doc_id: item for item in temporal.items}
        for result in evidence:
            item = temporal_by_doc.get(result.doc_id)
            if item is not None:
                result.metadata["temporal_in_force"] = item.in_force
                result.metadata["temporal_reason"] = item.reason
                result.metadata["research_as_of_date"] = temporal.as_of_date

        # -- Stage 9: Multi-agent review ---------------------------------
        review_stage = execute_stage(
            STAGE_SPEC_BY_NAME[StageName.MULTI_AGENT_REVIEW],
            _stage_input(
                StageName.MULTI_AGENT_REVIEW,
                trace.execution_id,
                query,
                research_date,
                depth,
                {"evidence_count": len(evidence)},
            ),
            lambda _inp: self._run_review(
                query, evidence, analysis, issues, temporal
            ),
            trace=trace,
            observation=observation,
        )
        verification: EvidenceVerificationReport = review_stage.data["verification"]
        assessment: EvidenceAssessment = review_stage.data["assessment"]
        corrective_info: Dict[str, Any] = {"attempted": False}

        # -- Corrective retrieval when evidence is insufficient/conflicting ----
        if (
            self.settings.ENABLE_CORRECTIVE_RETRIEVAL
            and assessment.decision in {"insufficient", "conflicting"}
            and assessment.corrective_queries
        ):
            additional, corrective_info = self._corrective_retrieval(
                query=query,
                analysis=analysis,
                existing=evidence,
                corrective_queries=assessment.corrective_queries,
                budget=budget,
                source_restrictions=source_restrictions,
            )
            if additional:
                evidence = self._merge_evidence(evidence, additional)[: budget["top_k"]]
                temporal_stage = execute_stage(
                    STAGE_SPEC_BY_NAME[StageName.LEGAL_VALIDITY],
                    _stage_input(
                        StageName.LEGAL_VALIDITY,
                        trace.execution_id,
                        query,
                        research_date,
                        depth,
                        {"evidence_count": len(evidence), "corrective": True},
                    ),
                    lambda _inp: self._run_temporal(evidence, research_date),
                    trace=trace,
                    observation=observation,
                    fallback=lambda _inp, exc: _stage_output(
                        StageName.LEGAL_VALIDITY,
                        "Verifikasi temporal corrective gagal.",
                        warnings=[str(exc)[:200]],
                        data={
                            "temporal": TemporalReport(
                                as_of_date=research_date,
                                status="unverified",
                                checked=len(evidence),
                                currently_in_force=0,
                                outdated=0,
                                future_effective=0,
                                revoked=0,
                                warnings=["Verifikasi temporal tidak tersedia."],
                            )
                        },
                    ),
                )
                temporal = temporal_stage.data["temporal"]
                for result in evidence:
                    item = {i.doc_id: i for i in temporal.items}.get(result.doc_id)
                    if item is not None:
                        result.metadata["temporal_in_force"] = item.in_force
                        result.metadata["temporal_reason"] = item.reason
                        result.metadata["research_as_of_date"] = temporal.as_of_date
                review_stage = execute_stage(
                    STAGE_SPEC_BY_NAME[StageName.MULTI_AGENT_REVIEW],
                    _stage_input(
                        StageName.MULTI_AGENT_REVIEW,
                        trace.execution_id,
                        query,
                        research_date,
                        depth,
                        {"evidence_count": len(evidence), "corrective": True},
                    ),
                    lambda _inp: self._run_review(
                        query, evidence, analysis, issues, temporal
                    ),
                    trace=trace,
                    observation=observation,
                )
                verification = review_stage.data["verification"]
                assessment = review_stage.data["assessment"]
                review_stage.data["corrective_retrieval"] = corrective_info

        # -- Stage 10: Answer synthesis + citation validation + guardrails
        synthesis_stage = execute_stage(
            STAGE_SPEC_BY_NAME[StageName.ANSWER_SYNTHESIS],
            _stage_input(
                StageName.ANSWER_SYNTHESIS,
                trace.execution_id,
                query,
                research_date,
                depth,
                {
                    "verification": verification.to_dict(),
                    "assessment": assessment.to_dict(),
                },
            ),
            lambda _inp: self._run_synthesis(
                query, analysis, verification, assessment, temporal, evidence
            ),
            trace=trace,
            observation=observation,
        )
        capture_llm_metadata(synthesis_stage, "answer_synthesis")
        synthesis = synthesis_stage.data
        structured_answer: StructuredLegalAnswer = synthesis["structured_answer"]
        guardrail_report = synthesis["guardrails"]
        citation_report = synthesis["citations"]

        elapsed_ms = int((time.perf_counter() - started_at) * 1000)
        synthesis_llm_call = dict(synthesis_stage.data.get("llm_call") or {})
        llm_usage = {
            "prompt_tokens": max(
                0, int(synthesis_llm_call.get("prompt_tokens") or 0)
            ),
            "completion_tokens": max(
                0, int(synthesis_llm_call.get("completion_tokens") or 0)
            ),
        }
        try:
            from services.model_registry import get_model_registry

            llm_usage["estimated_cost"] = get_model_registry().estimate_cost(
                "adjudicator",
                llm_usage["prompt_tokens"],
                llm_usage["completion_tokens"],
            )
        except Exception:
            llm_usage["estimated_cost"] = None

        observation.metadata.update(
            {
                "research_depth": depth.value,
                "jurisdiction": jurisdiction,
                "corpus_version": self.corpus_version(),
                "llm_usage": llm_usage,
                "evidence_count": len(evidence),
            }
        )
        observability.finish_execution(observation, status="succeeded")

        result = self._build_response(
            query=query,
            analysis=analysis,
            plan=plan,
            evidence=evidence,
            verification=verification,
            assessment=assessment,
            temporal=temporal,
            structured_answer=structured_answer,
            guardrails=guardrail_report,
            citations=citation_report,
            trace=trace,
            elapsed_ms=elapsed_ms,
            research_date=research_date,
            depth=depth,
            jurisdiction=jurisdiction,
            budgets=budget,
            stage_diagnostics={
                "corrective_retrieval": corrective_info,
                "llm_fallbacks": llm_fallbacks,
                "llm_last_call": synthesis_llm_call,
                "llm_usage": llm_usage,
                "hybrid": hybrid_stage.data.get("diagnostics", {}),
                "hierarchical": hier_stage.data.get("failures", []),
                "graph": graph_stage.data.get("warnings", []),
                "fusion": fusion_stage.data.get("diagnostics", {}),
            },
        )
        self._persist_history(result)
        return result

    # ------------------------------------------------------------------
    # Stage implementations
    # ------------------------------------------------------------------
    def _run_query_understanding(
        self,
        query: str,
        history: Optional[Sequence[Dict[str, str]]],
        research_date: str,
        jurisdiction: str,
        domains: Optional[Sequence[str]],
    ) -> StageOutput:
        analysis = self.query_analyzer.analyze(query, history, as_of_date=research_date)
        analysis.jurisdiction = jurisdiction or analysis.jurisdiction
        if domains:
            analysis.domain = list(dict.fromkeys(list(analysis.domain) + list(domains)))
        return _stage_output(
            StageName.QUERY_UNDERSTANDING,
            "Pertanyaan hukum diuraikan menjadi domain, pihak, isu, dan konteks temporal.",
            data={
                "analysis": analysis,
                "llm_call": dict(
                    getattr(self.query_analyzer.llm, "last_call_metadata", {})
                    or {}
                ),
            },
        )

    def _run_issue_decomposition(self, analysis: QueryAnalysis) -> StageOutput:
        issues = list(analysis.legal_issues)
        if not issues:
            issues = [analysis.main_question or "analisis_dasar_hukum"]
        subtasks = list(analysis.research_subtasks) or [
            issue.replace("_", " ") for issue in issues[:4]
        ]
        return _stage_output(
            StageName.ISSUE_DECOMPOSITION,
            f"{len(issues)} isu hukum dan {len(subtasks)} subtugas riset diidentifikasi.",
            data={
                "legal_issues": issues,
                "research_subtasks": subtasks,
                "requires_amendment_check": analysis.requires_amendment_check,
                "requires_temporal_verification": analysis.requires_temporal_verification,
            },
        )

    def _run_planning(
        self,
        query: str,
        analysis: QueryAnalysis,
        depth: ResearchDepth,
        source_restrictions: Optional[Sequence[str]],
    ) -> StageOutput:
        budget = self._budget(depth)
        plan = self.planner.plan(
            query,
            analysis,
            depth=depth.value,
            max_subtasks=budget["max_subtasks"],
            source_restrictions=source_restrictions,
        )
        return _stage_output(
            StageName.RESEARCH_PLANNING,
            f"Rencana riset berisi {len(plan.tasks)} subtugas (kedalaman {depth.value}).",
            data={
                "plan": plan,
                "llm_call": dict(
                    getattr(self.planner.llm, "last_call_metadata", {}) or {}
                ),
            },
        )

    def _run_hybrid(self, query: str, top_k: int) -> StageOutput:
        payload = self.researcher.retrieve_hybrid(query, top_k=top_k)
        results: List[RetrievalResult] = payload.get("results", [])
        diagnostics = payload.get("diagnostics", {})
        return _stage_output(
            StageName.HYBRID_RETRIEVAL,
            f"Retrieval dense+BM25 mengembalikan {len(results)} kandidat.",
            evidence_count=len(results),
            warnings=[
                "Salah satu kanal retrieval gagal; fusion dilanjutkan."
            ]
            if diagnostics.get("fallbacks")
            else [],
            data={"results": results, "diagnostics": diagnostics},
        )

    def _run_hierarchical(
        self, query: str, plan: ResearchPlan, budget: Dict[str, int]
    ) -> StageOutput:
        payload = self.researcher.retrieve_hierarchical(
            query, plan, top_k=budget["top_k"], parallel=budget["parallel"]
        )
        results = payload.get("results", [])
        return _stage_output(
            StageName.HIERARCHICAL_RETRIEVAL,
            f"Retrieval hierarkis mengembalikan {len(results)} ketentuan dengan konteks induk.",
            evidence_count=len(results),
            warnings=[
                "Sebagian subtugas hierarkis gagal." for _ in payload.get("failures", [])[:1]
            ],
            data={"results": results, "failures": payload.get("failures", [])},
        )

    def _run_graph(
        self,
        query: str,
        analysis: QueryAnalysis,
        budget: Dict[str, int],
        source_restrictions: Optional[Sequence[str]],
    ) -> StageOutput:
        payload = self.researcher.retrieve_graph(
            query,
            analysis,
            depth=budget["graph_depth"],
            source_restrictions=source_restrictions,
        )
        results = payload.get("results", [])
        return _stage_output(
            StageName.GRAPH_EXPANSION,
            f"Graf menambahkan {len(results)} node hubungan hukum.",
            evidence_count=len(results),
            warnings=list(payload.get("warnings", []))[:5],
            data={
                "results": results,
                "edges": payload.get("edges", []),
                "warnings": payload.get("warnings", []),
            },
        )

    def _run_fusion(
        self,
        query: str,
        candidates: Sequence[RetrievalResult],
        budget: Dict[str, int],
        source_restrictions: Optional[Sequence[str]],
    ) -> StageOutput:
        merged: Dict[str, RetrievalResult] = {}
        channels: Dict[str, int] = {}
        duplicates = 0
        for result in candidates:
            key = result.doc_id
            if key in merged:
                duplicates += 1
                existing = merged[key]
                if result.source and result.source not in existing.source:
                    existing.source = f"{existing.source}+{result.source}"
                if result.score > existing.score:
                    existing.score = result.score
                continue
            merged[key] = result
            for channel in str(result.source or "unknown").split("+"):
                channels[channel] = channels.get(channel, 0) + 1

        fused = sorted(merged.values(), key=lambda r: r.score, reverse=True)
        reranked = False
        rerank_error = None
        if self.hybrid_pipeline is not None:
            try:
                evaluator = getattr(self.hybrid_pipeline, "evaluator", None)
                if evaluator is not None and fused:
                    fused = evaluator.rerank(
                        query, fused[: max(budget["top_k"], 10)], top_k=budget["top_k"]
                    )
                    reranked = True
            except Exception as exc:
                rerank_error = type(exc).__name__
                logger.warning("reranking failed; preserving fusion order: %s", exc)

        fused = fused[: budget["top_k"]]
        return _stage_output(
            StageName.EVIDENCE_FUSION,
            f"{len(fused)} bukti unik setelah deduplikasi dan "
            + ("reranking." if reranked else "pengurutan fusion."),
            evidence_count=len(fused),
            warnings=(
                ["Reranker tidak tersedia; urutan fusion dipertahankan."]
                if rerank_error
                else []
            ),
            data={
                "results": fused,
                "reranked": reranked,
                "diagnostics": {
                    "input_candidates": len(candidates),
                    "duplicates_removed": duplicates,
                    "channels": channels,
                    "rerank_error": rerank_error,
                },
            },
        )

    def _corrective_retrieval(
        self,
        *,
        query: str,
        analysis: QueryAnalysis,
        existing: Sequence[RetrievalResult],
        corrective_queries: Sequence[str],
        budget: Dict[str, int],
        source_restrictions: Optional[Sequence[str]],
    ) -> tuple[List[RetrievalResult], Dict[str, Any]]:
        """Run bounded retrieval for missing issues, then let the auditor re-check."""
        info: Dict[str, Any] = {
            "attempted": True,
            "queries": list(corrective_queries)[:4],
            "channels": {},
            "failures": [],
        }
        pool: List[RetrievalResult] = []
        for corrective_query in list(corrective_queries)[:4]:
            try:
                results = self.hierarchical_store.search(
                    corrective_query,
                    top_k=max(2, budget["top_k"] // 2),
                )
                pool.extend(results)
                info["channels"]["hierarchical"] = (
                    info["channels"].get("hierarchical", 0) + len(results)
                )
            except Exception as exc:
                info["failures"].append(
                    {"channel": "hierarchical", "error": type(exc).__name__}
                )
            if self.hybrid_pipeline is not None:
                try:
                    diagnostics: Dict[str, Any] = {}
                    results = self.hybrid_pipeline.retrieve(
                        corrective_query,
                        top_k=max(2, budget["top_k"] // 2),
                        rerank=False,
                        diagnostics=diagnostics,
                    )
                    pool.extend(results)
                    info["channels"]["hybrid"] = (
                        info["channels"].get("hybrid", 0) + len(results)
                    )
                except Exception as exc:
                    info["failures"].append(
                        {"channel": "hybrid", "error": type(exc).__name__}
                    )
        try:
            graph_payload = self.researcher.retrieve_graph(
                " ".join(corrective_queries[:2]),
                analysis,
                depth=budget["graph_depth"],
                source_restrictions=source_restrictions,
            )
            pool.extend(graph_payload.get("results", []))
            info["channels"]["graph"] = len(graph_payload.get("results", []))
        except Exception as exc:
            info["failures"].append({"channel": "graph", "error": type(exc).__name__})

        existing_ids = {result.doc_id for result in existing}
        added = [result for result in pool if result.doc_id not in existing_ids]
        info["added"] = len(added)
        info["existing"] = len(existing_ids)
        return added, info

    @staticmethod
    def _merge_evidence(
        existing: Sequence[RetrievalResult], additional: Sequence[RetrievalResult]
    ) -> List[RetrievalResult]:
        merged: Dict[str, RetrievalResult] = {}
        for result in list(existing) + list(additional):
            key = result.doc_id
            if key not in merged:
                merged[key] = result
                continue
            current = merged[key]
            if result.source and result.source not in current.source:
                current.source = f"{current.source}+{result.source}"
            current.score = max(current.score, result.score)
        return sorted(merged.values(), key=lambda item: item.score, reverse=True)

    def _run_temporal(
        self, evidence: Sequence[RetrievalResult], research_date: str
    ) -> StageOutput:
        report = self.temporal_verifier.verify(evidence, research_date)
        return _stage_output(
            StageName.LEGAL_VALIDITY,
            f"{report.currently_in_force}/{report.checked} ketentuan berlaku per {research_date}.",
            evidence_count=report.checked,
            warnings=report.warnings[:5],
            data={"temporal": report},
        )

    def _run_review(
        self,
        query: str,
        evidence: Sequence[RetrievalResult],
        analysis: QueryAnalysis,
        issues: Sequence[str],
        temporal: TemporalReport,
    ) -> StageOutput:
        # Ensure the auditor uses the validated research date.
        analysis.temporal_context.as_of_date = temporal.as_of_date
        verification = self.auditor.audit(query, list(evidence), analysis)
        assessment = self.assessor.assess(
            query,
            evidence,
            legal_issues=list(issues or analysis.legal_issues),
            temporal=temporal,
            conflicts=verification.source_conflicts,
        )
        # Keep the legacy verification verdict aligned with the richer
        # assessment, without erasing the auditor's conflict findings.
        if assessment.decision == "sufficient" and verification.evidence_status not in {
            "conflicting"
        }:
            verification.evidence_status = "sufficient"
        elif assessment.decision == "conflicting":
            verification.evidence_status = "conflicting"
        elif assessment.decision == "insufficient" and verification.evidence_status == "sufficient":
            verification.evidence_status = "partial"

        warnings = list(verification.summary_notes) + list(assessment.warnings)
        return _stage_output(
            StageName.MULTI_AGENT_REVIEW,
            f"Researcher, Auditor, dan Temporal Agent menilai bukti: {assessment.decision}.",
            evidence_count=len(evidence),
            warnings=warnings[:8],
            data={"verification": verification, "assessment": assessment},
        )

    def _run_synthesis(
        self,
        query: str,
        analysis: QueryAnalysis,
        verification: EvidenceVerificationReport,
        assessment: EvidenceAssessment,
        temporal: TemporalReport,
        evidence: Sequence[RetrievalResult],
    ) -> StageOutput:
        structured = self.adjudicator.adjudicate(
            query=query,
            analysis=analysis,
            verification=verification,
            evidence=evidence,
        )
        citations = self.citation_validator.validate(
            structured.full_markdown_answer,
            evidence,
            as_of_date=temporal.as_of_date,
        )
        guardrail_report = self.guardrails.enforce(
            raw_answer=structured.full_markdown_answer,
            verification=verification,
            assessment=assessment,
            temporal=temporal,
            citations=citations,
        )
        # Reflect guardrail outcome in the structured container.
        structured.abstained = guardrail_report.abstained
        structured.full_markdown_answer = guardrail_report.final_answer
        structured.disclaimer = guardrail_report.disclaimer
        structured.executive_summary = (
            guardrail_report.sections.get("executive_summary")
            or structured.executive_summary
        )
        structured.legal_issues = (
            guardrail_report.sections.get("legal_issues") or structured.legal_issues
        )
        structured.applicable_regulations = (
            guardrail_report.sections.get("applicable_regulations")
            or structured.applicable_regulations
        )
        structured.relevant_articles = (
            guardrail_report.sections.get("relevant_articles")
            or structured.relevant_articles
        )
        structured.legal_interpretation = (
            guardrail_report.sections.get("legal_interpretation")
            or structured.legal_interpretation
        )
        structured.regulatory_relationships = (
            guardrail_report.sections.get("regulatory_relationships")
            or structured.regulatory_relationships
        )
        structured.potential_conflicts = (
            guardrail_report.sections.get("potential_conflicts")
            or structured.potential_conflicts
        )
        structured.legal_risks = (
            guardrail_report.sections.get("legal_risks") or structured.legal_risks
        )
        structured.conclusion = "\n".join(
            guardrail_report.sections.get("conclusion") or [structured.conclusion]
        )[:800]
        structured.sources_and_references = (
            guardrail_report.sections.get("sources_and_references")
            or structured.sources_and_references
        )
        structured.limitations = guardrail_report.limitations
        structured.citations = [
            {
                "doc_id": item.doc_id,
                "citation": item.citation,
                "channel": item.channel,
                "status": item.status,
            }
            for item in self._evidence_citation_items(evidence)
        ]
        return _stage_output(
            StageName.ANSWER_SYNTHESIS,
            "Jawaban tersintesis, divalidasi sitasinya, dan diperiksa guardrails.",
            evidence_count=len(evidence),
            warnings=(
                guardrail_report.limitations[:5]
                if guardrail_report.abstained
                else []
            ),
            data={
                "structured_answer": structured,
                "guardrails": guardrail_report,
                "citations": citations,
                "llm_call": dict(
                    getattr(self.adjudicator.llm, "last_call_metadata", {}) or {}
                ),
            },
        )

    # ------------------------------------------------------------------
    # Response assembly
    # ------------------------------------------------------------------
    def _build_response(
        self,
        *,
        query: str,
        analysis: QueryAnalysis,
        plan: ResearchPlan,
        evidence: Sequence[RetrievalResult],
        verification: EvidenceVerificationReport,
        assessment: EvidenceAssessment,
        temporal: TemporalReport,
        structured_answer: StructuredLegalAnswer,
        guardrails: Any,
        citations: Any,
        trace: PipelineTrace,
        elapsed_ms: int,
        research_date: str,
        depth: ResearchDepth,
        jurisdiction: str,
        budgets: Dict[str, int],
        stage_diagnostics: Dict[str, Any],
    ) -> Dict[str, Any]:
        sources = [item.to_dict() for item in verification.verified_items]
        evidence_payload = [self._evidence_dict(r) for r in evidence]
        traces = self._legacy_traces(
            analysis, plan, evidence, verification, structured_answer, trace
        )
        sections = {
            "order": [
                "executive_summary",
                "legal_issues",
                "applicable_regulations",
                "relevant_articles",
                "legal_interpretation",
                "regulatory_relationships",
                "potential_conflicts",
                "legal_risks",
                "conclusion",
                "sources_and_references",
            ],
            "labels": {
                "executive_summary": "Ringkasan Eksekutif",
                "legal_issues": "Isu Hukum",
                "applicable_regulations": "Peraturan yang Berlaku",
                "relevant_articles": "Pasal yang Relevan",
                "legal_interpretation": "Interpretasi Hukum",
                "regulatory_relationships": "Hubungan Antarperaturan",
                "potential_conflicts": "Potensi Konflik",
                "legal_risks": "Risiko Hukum",
                "conclusion": "Kesimpulan",
                "sources_and_references": "Sumber dan Rujukan",
            },
            "sections": {
                "executive_summary": structured_answer.executive_summary,
                "legal_issues": structured_answer.legal_issues,
                "applicable_regulations": structured_answer.applicable_regulations,
                "relevant_articles": structured_answer.relevant_articles,
                "legal_interpretation": structured_answer.legal_interpretation,
                "regulatory_relationships": structured_answer.regulatory_relationships,
                "potential_conflicts": structured_answer.potential_conflicts,
                "legal_risks": structured_answer.legal_risks,
                "conclusion": [structured_answer.conclusion]
                if structured_answer.conclusion
                else [],
                "sources_and_references": structured_answer.sources_and_references,
            },
        }
        return {
            "execution_id": trace.execution_id,
            "query": query,
            "answer": guardrails.final_answer,
            "structured_output": {
                **structured_answer.model_dump(),
                "sections": sections,
                "guardrails": guardrails.to_dict(),
            },
            "sections": sections,
            "verification": verification.to_dict(),
            "assessment": assessment.to_dict(),
            "temporal_verification": temporal.to_dict(),
            "citation_validation": citations.to_dict(),
            "guardrails": guardrails.to_dict(),
            "query_analysis": analysis.model_dump(),
            "research_plan": plan.model_dump(),
            "retrieval_diagnostics": stage_diagnostics,
            "pipeline": trace.summary(),
            "traces": traces,
            "elapsed_ms": elapsed_ms,
            "sources": sources,
            "evidence": evidence_payload,
            "research_date": research_date,
            "jurisdiction": jurisdiction,
            "research_depth": depth.value,
            "budgets": budgets,
            "configuration": {
                "llm_provider": self.settings.LLM_PROVIDER,
                "llm_model": self.settings.OPENROUTER_MODEL
                if self.settings.LLM_PROVIDER == "openrouter"
                else self.settings.LLM_MODEL,
                "embedding_model": self.settings.DENSE_EMBEDDING_MODEL,
                "reranker_model": self.settings.RERANKER_MODEL,
                "fusion_mode": self.settings.FUSION_MODE,
                "corpus_version": self.corpus_version(),
            },
            "corpus_version": self.corpus_version(),
            "disclaimer": guardrails.disclaimer,
        }

    def _legacy_traces(
        self,
        analysis: QueryAnalysis,
        plan: ResearchPlan,
        evidence: Sequence[RetrievalResult],
        verification: EvidenceVerificationReport,
        structured_answer: StructuredLegalAnswer,
        trace: PipelineTrace,
    ) -> List[Dict[str, Any]]:
        """Five stable agent traces kept for API compatibility.

        The full ten-stage timeline is available under ``pipeline.stages``.
        """
        by_stage = trace.stages

        def stage(name: StageName) -> StageOutput:
            return by_stage.get(name.value, StageOutput(stage=name, status=StageStatus.PENDING))

        return [
            {
                "stage": 1,
                "role": "Query Analyzer",
                "name": "Legal Query Understanding",
                "status": stage(StageName.QUERY_UNDERSTANDING).status.value,
                "duration_ms": stage(StageName.QUERY_UNDERSTANDING).duration_ms,
                "details": {
                    "intent": analysis.intent,
                    "domain": analysis.domain,
                    "entities": analysis.entities,
                    "parties": analysis.parties,
                    "as_of_date": analysis.temporal_context.as_of_date,
                    "legal_issues": analysis.legal_issues,
                    "requires_case_law": analysis.requires_case_law,
                },
            },
            {
                "stage": 2,
                "role": "Research Planner",
                "name": "Decomposition & Strategy",
                "status": stage(StageName.RESEARCH_PLANNING).status.value,
                "duration_ms": stage(StageName.RESEARCH_PLANNING).duration_ms,
                "details": {
                    "subtasks_count": len(plan.tasks),
                    "tasks": [t.model_dump() for t in plan.tasks],
                    "research_depth": plan.research_depth,
                    "concurrency_limit": plan.concurrency_limit,
                },
            },
            {
                "stage": 3,
                "role": "Researcher Agent",
                "name": "Multi-Channel Retrieval & Graph Traversal",
                "status": stage(StageName.HIERARCHICAL_RETRIEVAL).status.value,
                "duration_ms": sum(
                    stage(s).duration_ms
                    for s in (
                        StageName.HYBRID_RETRIEVAL,
                        StageName.HIERARCHICAL_RETRIEVAL,
                        StageName.GRAPH_EXPANSION,
                        StageName.EVIDENCE_FUSION,
                    )
                ),
                "details": {
                    "total_candidates": len(evidence),
                    "channels_used": sorted(
                        {
                            channel
                            for item in evidence
                            for channel in str(item.source or "").split("+")
                            if channel
                        }
                    ),
                    "top_sources": [e.citation() for e in evidence[:4]],
                },
            },
            {
                "stage": 4,
                "role": "Auditor Agent",
                "name": "Evidence, Temporal & Conflict Audit",
                "status": stage(StageName.MULTI_AGENT_REVIEW).status.value,
                "duration_ms": stage(StageName.MULTI_AGENT_REVIEW).duration_ms,
                "details": {
                    "evidence_status": verification.evidence_status,
                    "coverage": verification.coverage,
                    "temporal_validity": verification.temporal_validity,
                    "conflicts_detected": len(verification.source_conflicts),
                    "warnings": verification.summary_notes,
                },
            },
            {
                "stage": 5,
                "role": "Adjudicator Agent",
                "name": "Verified Legal Synthesis",
                "status": stage(StageName.ANSWER_SYNTHESIS).status.value,
                "duration_ms": stage(StageName.ANSWER_SYNTHESIS).duration_ms,
                "details": {
                    "sections_count": 10,
                    "abstained": structured_answer.abstained,
                    "primary_basis": structured_answer.legal_basis[:3],
                    "confidence": "high"
                    if verification.evidence_status == "sufficient"
                    else "medium",
                },
            },
        ]

    @staticmethod
    def _evidence_dict(result: RetrievalResult) -> Dict[str, Any]:
        meta = dict(result.metadata or {})
        kind = str(meta.get("type") or "").upper()
        origin = str(meta.get("data_origin") or "").lower()
        authority = str(meta.get("source_authority") or "").lower()
        if origin == "demonstration":
            source_class = "demonstration"
        elif kind.startswith("PUTUSAN"):
            source_class = "court_decision"
        elif kind in {"UU", "UUD"}:
            source_class = "primary_legislation"
        elif kind in {"PP", "PERPRES", "PERMEN", "PERATURAN"}:
            source_class = "implementing_regulation"
        elif kind == "REGULATION":
            title_upper = str(meta.get("title") or "").upper()
            if title_upper.startswith("PUTUSAN"):
                source_class = "court_decision"
            elif title_upper.startswith(("UU", "UUD")):
                source_class = "primary_legislation"
            elif title_upper.startswith(("PP", "PERPRES", "PERMEN")):
                source_class = "implementing_regulation"
            else:
                source_class = "primary_legislation"
        elif authority == "secondary":
            source_class = "secondary_commentary"
        elif kind == "LEGAL_CONCEPT":
            source_class = "legal_concept"
        else:
            source_class = "unknown"
        return {
            "doc_id": result.doc_id,
            "title": meta.get("title"),
            "type": meta.get("type"),
            "number": meta.get("number"),
            "year": meta.get("year"),
            "article": meta.get("article"),
            "paragraph": meta.get("paragraph"),
            "chapter": meta.get("chapter"),
            "citation": result.citation(),
            "status": meta.get("status"),
            "effective_from": meta.get("effective_from"),
            "effective_until": meta.get("effective_until"),
            "source_url": meta.get("source_url"),
            "source_authority": meta.get("source_authority"),
            "data_origin": meta.get("data_origin"),
            "source_class": source_class,
            "provenance": meta.get("provenance"),
            "retrieval_channel": meta.get("retrieval_channel") or result.source,
            "retrieval_score": round(
                float(meta.get("pre_rerank_score", result.score)), 4
            ),
            "reranker_score": (
                round(float(meta["reranker_score"]), 4)
                if meta.get("reranker_score") is not None
                else None
            ),
            "text_excerpt": result.document[:700],
        }

    @staticmethod
    def _evidence_citation_items(evidence: Sequence[RetrievalResult]) -> List[Any]:
        # Small adapter so structured_output.citations has a stable, inspectable
        # shape without importing another schema into the synthesis path.
        from types import SimpleNamespace

        return [
            SimpleNamespace(
                doc_id=r.doc_id,
                citation=r.citation(),
                channel=r.metadata.get("retrieval_channel") or r.source,
                status=r.metadata.get("status"),
            )
            for r in evidence
        ]

    def _persist_history(self, result: Dict[str, Any]) -> None:
        try:
            from services.history_service import get_history_service

            get_history_service().save_execution(result)
        except Exception as exc:
            logger.warning("research history persistence skipped: %s", exc)

    def _restrict_sources(
        self,
        evidence: Sequence[RetrievalResult],
        source_restrictions: Optional[Sequence[str]],
    ) -> List[RetrievalResult]:
        if not source_restrictions:
            return list(evidence)
        allowed = {s.strip().lower() for s in source_restrictions if s and s.strip()}
        if not allowed:
            return list(evidence)

        def matches(result: RetrievalResult) -> bool:
            meta = result.metadata
            origin = str(meta.get("data_origin", "")).lower()
            authority = str(meta.get("source_authority", "")).lower()
            kind = str(meta.get("type", "")).lower()
            if "verified" in allowed and origin == "verified":
                return True
            if "demonstration" in allowed and origin in {"demonstration", "seed"}:
                return True
            if "official" in allowed and authority in {"official", "precedent"}:
                return True
            if "primary" in allowed and kind in {"uu", "uud"}:
                return True
            if "implementing" in allowed and kind in {"pp", "perpres", "permen"}:
                return True
            if "court" in allowed and kind.startswith("putusan"):
                return True
            if "secondary" in allowed and authority == "secondary":
                return True
            return False

        filtered = [r for r in evidence if matches(r)]
        # Never let a UI filter create a misleading empty evidence set.
        return filtered or list(evidence)

    @staticmethod
    def _budget(depth: ResearchDepth) -> Dict[str, int]:
        settings = get_settings()
        if depth == ResearchDepth.QUICK:
            return {
                "top_k": settings.RESEARCH_QUICK_TOP_K,
                "max_subtasks": 2,
                "graph_depth": 1,
                "parallel": 2,
            }
        if depth == ResearchDepth.COMPREHENSIVE:
            return {
                "top_k": settings.RESEARCH_COMPREHENSIVE_TOP_K,
                "max_subtasks": settings.RESEARCH_MAX_SUBTASKS,
                "graph_depth": 3,
                "parallel": settings.RESEARCH_PARALLELISM,
            }
        return {
            "top_k": settings.RESEARCH_STANDARD_TOP_K,
            "max_subtasks": 4,
            "graph_depth": 2,
            "parallel": settings.RESEARCH_PARALLELISM,
        }

    @staticmethod
    def _validate_date(value: Optional[str]) -> str:
        if not value:
            return date.today().isoformat()
        try:
            return date.fromisoformat(str(value)[:10]).isoformat()
        except ValueError:
            logger.warning("invalid research date %r; using today", value)
            return date.today().isoformat()

    def corpus_version(self) -> str:
        import hashlib

        payload = "|".join(
            sorted(
                f"{node.id}:{hash(node.text)}"
                for node in self.hierarchical_store.snapshot_nodes()
            )
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def _empty_response(
        self, query: str, research_date: str, trace: PipelineTrace
    ) -> Dict[str, Any]:
        message = "Silakan ajukan pertanyaan hukum yang spesifik."
        return {
            "execution_id": trace.execution_id,
            "query": query,
            "answer": message,
            "structured_output": {},
            "sections": {"order": [], "labels": {}, "sections": {}},
            "verification": {
                "evidence_status": "insufficient",
                "coverage": 0.0,
                "temporal_validity": "unverified",
                "source_conflicts": [],
                "missing_issues": [],
                "requires_human_review": True,
                "verified_items": [],
                "summary_notes": [message],
            },
            "assessment": {"decision": "insufficient"},
            "temporal_verification": {
                "as_of_date": research_date,
                "status": "unverified",
                "checked": 0,
            },
            "citation_validation": {"valid": False},
            "guardrails": {"abstained": True},
            "query_analysis": {},
            "research_plan": {},
            "pipeline": trace.summary(),
            "traces": [],
            "elapsed_ms": 0,
            "sources": [],
            "evidence": [],
            "research_date": research_date,
            "disclaimer": "Alat riset hukum; bukan pengganti nasihat hukum profesional.",
        }


# Singleton accessor
_legal_intelligence_service: Optional[LegalIntelligenceService] = None
_legal_intelligence_service_lock = threading.Lock()


def get_legal_intelligence_service() -> LegalIntelligenceService:
    global _legal_intelligence_service
    if _legal_intelligence_service is None:
        with _legal_intelligence_service_lock:
            if _legal_intelligence_service is None:
                _legal_intelligence_service = LegalIntelligenceService()
    return _legal_intelligence_service


def reset_legal_intelligence_service() -> None:
    global _legal_intelligence_service
    _legal_intelligence_service = None