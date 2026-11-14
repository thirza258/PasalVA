"""Indonesian Legal Intelligence Orchestrator.

Implements the complete 7-stage pipeline:
1. Legal Query Understanding
2. Legal Research Planner
3. Multi-Channel Legal Retrieval (Dense, BM25, Hierarchical, Graph)
4. Evidence Fusion and Reranking
5. Multi-Dimensional Evidence Verification
6. Multi-Agent Reasoning (Researcher, Auditor, Adjudicator)
7. Verified Structured Legal Answer (8 sections with claim citations)
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional, Sequence

from core.config import get_settings
from services.evidence_verification import EvidenceVerificationReport, LegalEvidenceVerifier
from services.hierarchical_retriever import HierarchicalLegalStore, get_hierarchical_store
from services.legal_agents import (
    AdjudicatorAgent,
    AgentTurnTrace,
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

logger = logging.getLogger(__name__)


class LegalIntelligenceService:
    """Master orchestrator for PasalVA Legal Intelligence."""

    def __init__(
        self,
        llm_client: Optional[OpenRouterClient] = None,
        hybrid_pipeline: Optional[HybridRAGPipeline] = None,
        hierarchical_store: Optional[HierarchicalLegalStore] = None,
        graph: Optional[LegalKnowledgeGraph] = None,
        verifier: Optional[LegalEvidenceVerifier] = None,
    ):
        settings = get_settings()
        self.settings = settings
        self.llm_client = llm_client or OpenRouterClient()
        self.graph = graph or get_legal_graph()
        self.hierarchical_store = hierarchical_store or get_hierarchical_store()
        self.hybrid_pipeline = hybrid_pipeline
        self.verifier = verifier or LegalEvidenceVerifier(graph=self.graph)

        # Initialize specialized agents
        self.query_analyzer = QueryUnderstandingAgent(self.llm_client)
        self.planner = ResearchPlannerAgent(self.llm_client)
        self.researcher = ResearcherAgent(
            hybrid_pipeline=self.hybrid_pipeline,
            hierarchical_store=self.hierarchical_store,
            graph=self.graph,
        )
        self.auditor = AuditorAgent(verifier=self.verifier)
        self.adjudicator = AdjudicatorAgent(self.llm_client)

    def analyze_legal_question(
        self,
        query: str,
        conversation_history: Optional[Sequence[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        """Execute the end-to-end multi-agent legal reasoning pipeline with full trace."""
        started_at = time.perf_counter()
        traces: List[Dict[str, Any]] = []

        # --- Stage 1: Legal Query Understanding ---
        analysis: QueryAnalysis = self.query_analyzer.analyze(query, conversation_history)
        traces.append({
            "stage": 1,
            "role": "Query Analyzer",
            "name": "Legal Query Understanding",
            "details": {
                "intent": analysis.intent,
                "domain": analysis.domain,
                "entities": analysis.entities,
                "as_of_date": analysis.temporal_context.as_of_date,
                "legal_issues": analysis.legal_issues,
                "requires_case_law": analysis.requires_case_law,
            },
        })

        # --- Stage 2: Legal Research Planner ---
        plan: ResearchPlan = self.planner.plan(query, analysis)
        traces.append({
            "stage": 2,
            "role": "Research Planner",
            "name": "Decomposition & Strategy",
            "details": {
                "subtasks_count": len(plan.tasks),
                "tasks": [t.model_dump() for t in plan.tasks],
            },
        })

        # --- Stage 3 & 4: Multi-Channel Retrieval & Fusion ---
        evidence: List[RetrievalResult] = self.researcher.gather_evidence(query, plan, analysis)
        traces.append({
            "stage": 3,
            "role": "Researcher Agent",
            "name": "Multi-Channel Retrieval & Graph Traversal",
            "details": {
                "total_candidates": len(evidence),
                "channels_used": ["hierarchical", "knowledge_graph", "sparse_bm25", "dense"],
                "top_sources": [e.citation() for e in evidence[:4]],
            },
        })

        # --- Stage 5: Multi-Dimensional Evidence Verification ---
        verification: EvidenceVerificationReport = self.auditor.audit(query, evidence, analysis)
        traces.append({
            "stage": 4,
            "role": "Auditor Agent",
            "name": "Evidence & Temporal Validity Audit",
            "details": {
                "evidence_status": verification.evidence_status,
                "coverage": verification.coverage,
                "temporal_validity": verification.temporal_validity,
                "conflicts_detected": len(verification.source_conflicts),
                "warnings": verification.summary_notes,
            },
        })

        # --- Stage 6 & 7: Adjudication & 8-Part Structured Answer ---
        structured_answer: StructuredLegalAnswer = self.adjudicator.adjudicate(
            query=query,
            analysis=analysis,
            verification=verification,
            evidence=evidence,
        )
        traces.append({
            "stage": 5,
            "role": "Adjudicator Agent",
            "name": "Verified Legal Synthesis",
            "details": {
                "sections_count": 8,
                "primary_basis": structured_answer.legal_basis[:3],
                "confidence": "high" if verification.evidence_status == "sufficient" else "medium",
            },
        })

        elapsed_ms = int((time.perf_counter() - started_at) * 1000)

        return {
            "query": query,
            "answer": structured_answer.full_markdown_answer,
            "structured_output": structured_answer.model_dump(),
            "verification": verification.to_dict(),
            "query_analysis": analysis.model_dump(),
            "research_plan": plan.model_dump(),
            "traces": traces,
            "elapsed_ms": elapsed_ms,
            "sources": [item.to_dict() for item in verification.verified_items],
        }


# Singleton accessor
_legal_intelligence_service: Optional[LegalIntelligenceService] = None


def get_legal_intelligence_service() -> LegalIntelligenceService:
    global _legal_intelligence_service
    if _legal_intelligence_service is None:
        _legal_intelligence_service = LegalIntelligenceService()
    return _legal_intelligence_service
