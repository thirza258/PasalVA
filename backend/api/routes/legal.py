"""FastAPI routes for Indonesian Legal Intelligence System.

Exposes endpoints for:
- Full Multi-Agent Legal Analysis (/analyze)
- Legal Research Planning (/plan)
- Knowledge Graph Explorer (/graph)
- Hierarchical Document Explorer (/documents)
- Case / Contract Compliance Analysis (/compliance)
- Indonesian Legal RAG Benchmark (/benchmark/run)
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core.deps import get_pipeline
from services.benchmark_service import BenchmarkEvaluator
from services.hierarchical_retriever import get_hierarchical_store
from services.legal_graph import get_legal_graph
from services.legal_intelligence_service import LegalIntelligenceService, get_legal_intelligence_service

logger = logging.getLogger(__name__)

router = APIRouter(tags=["legal-intelligence"])


# --- Request & Response Models ---

class LegalAnalyzeRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=4000)
    as_of_date: Optional[str] = None
    history: Optional[List[Dict[str, str]]] = None


class ComplianceCheckRequest(BaseModel):
    scenario_text: str = Field(..., min_length=10, max_length=10000)
    contract_clauses: Optional[List[str]] = None
    target_domains: Optional[List[str]] = None


class BenchmarkRunRequest(BaseModel):
    max_samples: Optional[int] = Field(default=None, ge=1, le=50)


# --- Endpoints ---

@router.post("/analyze")
def analyze_legal_question(
    request: LegalAnalyzeRequest,
    legal_service: LegalIntelligenceService = Depends(get_legal_intelligence_service),
):
    """Execute end-to-end multi-agent legal reasoning over Indonesian law."""
    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    try:
        return legal_service.analyze_legal_question(
            query=query,
            conversation_history=request.history,
        )
    except Exception as exc:
        logger.exception("Legal analysis pipeline failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Legal analysis failed: {exc}") from exc


@router.post("/plan")
def plan_legal_research(
    request: LegalAnalyzeRequest,
    legal_service: LegalIntelligenceService = Depends(get_legal_intelligence_service),
):
    """Generate structured legal query analysis and research task decomposition."""
    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    try:
        analysis = legal_service.query_analyzer.analyze(query, request.history)
        plan = legal_service.planner.plan(query, analysis)
        return {
            "query": query,
            "query_analysis": analysis.model_dump(),
            "research_plan": plan.model_dump(),
        }
    except Exception as exc:
        logger.exception("Legal research planning failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Planning failed: {exc}") from exc


@router.get("/graph")
def get_legal_knowledge_graph():
    """Export the Indonesian Legal Knowledge Graph nodes, edges, and statistics."""
    graph = get_legal_graph()
    return graph.export_graph_for_ui()


@router.get("/documents")
def get_hierarchical_documents():
    """Browse hierarchical legal instruments, articles, paragraphs, and statuses."""
    store = get_hierarchical_store()
    nodes = [
        {
            "id": n.id,
            "instrument_id": n.instrument_id,
            "instrument_title": n.instrument_title,
            "instrument_type": n.instrument_type,
            "number": n.number,
            "year": n.year,
            "status": n.status,
            "chapter": n.chapter,
            "article": n.article,
            "paragraph": n.paragraph,
            "text": n.text,
            "citation": n.full_citation(),
            "source_authority": n.source_authority,
            "source_url": n.source_url,
        }
        for n in store.nodes.values()
    ]
    return {
        "total_provisions": len(nodes),
        "documents": nodes,
    }


@router.post("/compliance")
def check_compliance(
    request: ComplianceCheckRequest,
    legal_service: LegalIntelligenceService = Depends(get_legal_intelligence_service),
):
    """Analyze a factual case scenario or contract clause for statutory compliance and risks."""
    scenario = request.scenario_text.strip()
    query = (
        f"Analisis kepatuhan hukum dan potensi pelanggaran perundang-undangan Indonesia "
        f"terhadap skenario/klausul berikut:\n{scenario}"
    )
    try:
        result = legal_service.analyze_legal_question(query=query)
        return {
            "scenario": scenario,
            "compliance_opinion": result.get("answer"),
            "verification": result.get("verification"),
            "applicable_sources": result.get("sources"),
            "traces": result.get("traces"),
        }
    except Exception as exc:
        logger.exception("Compliance check failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Compliance check failed: {exc}") from exc


@router.post("/benchmark/run")
def run_benchmark(
    request: BenchmarkRunRequest = BenchmarkRunRequest(),
    legal_service: LegalIntelligenceService = Depends(get_legal_intelligence_service),
):
    """Run Indonesian Legal RAG Benchmark (ILR-Bench) and return quality metrics."""
    try:
        evaluator = BenchmarkEvaluator(legal_service=legal_service)
        return evaluator.run_benchmark(max_samples=request.max_samples)
    except Exception as exc:
        logger.exception("Benchmark run failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Benchmark run failed: {exc}") from exc
