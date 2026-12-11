"""FastAPI routes for the Indonesian Legal Intelligence platform."""

from __future__ import annotations

import logging
from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from core.pipeline import stage_plan
from services.benchmark_service import BenchmarkEvaluator
from services.hierarchical_retriever import get_hierarchical_store
from services.legal_graph import RelationType, get_legal_graph
from services.legal_intelligence_service import (
    LegalIntelligenceService,
    get_legal_intelligence_service,
)
from services.platform_service import get_platform_service

logger = logging.getLogger(__name__)

router = APIRouter(tags=["legal-intelligence"])


# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------


class LegalAnalyzeRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=4000)
    as_of_date: Optional[str] = None
    history: Optional[List[Dict[str, str]]] = None
    jurisdiction: str = Field(default="Indonesia", min_length=2, max_length=64)
    domains: List[str] = Field(default_factory=list, max_length=12)
    depth: str = Field(default="standard", pattern="^(quick|standard|comprehensive)$")
    source_restrictions: List[str] = Field(default_factory=list, max_length=12)

    @field_validator("as_of_date")
    @classmethod
    def _valid_date(cls, value: Optional[str]) -> Optional[str]:
        if value in (None, ""):
            return None
        try:
            return date.fromisoformat(value[:10]).isoformat()
        except ValueError as exc:
            raise ValueError("as_of_date must be an ISO date (YYYY-MM-DD)") from exc


class ComplianceCheckRequest(BaseModel):
    scenario_text: str = Field(..., min_length=10, max_length=10000)
    contract_clauses: Optional[List[str]] = Field(default_factory=list, max_length=100)
    target_domains: Optional[List[str]] = Field(default_factory=list, max_length=12)
    mode: str = Field(default="scenario", pattern="^(scenario|contract|employment|consumer|business)$")
    as_of_date: Optional[str] = None

    @field_validator("as_of_date")
    @classmethod
    def _valid_date(cls, value: Optional[str]) -> Optional[str]:
        if value in (None, ""):
            return None
        try:
            return date.fromisoformat(value[:10]).isoformat()
        except ValueError as exc:
            raise ValueError("as_of_date must be an ISO date (YYYY-MM-DD)") from exc


class BenchmarkRunRequest(BaseModel):
    max_samples: Optional[int] = Field(default=None, ge=1, le=50)
    baseline_run_id: Optional[str] = None


class QueryValidationRequest(BaseModel):
    query: str = Field(..., max_length=4000)
    as_of_date: Optional[str] = None


# ---------------------------------------------------------------------------
# Research
# ---------------------------------------------------------------------------


@router.post("/analyze")
def analyze_legal_question(
    request: LegalAnalyzeRequest,
    legal_service: LegalIntelligenceService = Depends(get_legal_intelligence_service),
):
    """Execute end-to-end evidence-backed legal research."""
    query = request.query.strip()
    if len(query) < 2:
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    try:
        return legal_service.analyze_legal_question(
            query=query,
            conversation_history=request.history,
            as_of_date=request.as_of_date,
            research_depth=request.depth,
            jurisdiction=request.jurisdiction,
            domains=request.domains,
            source_restrictions=request.source_restrictions,
        )
    except Exception as exc:
        logger.exception("Legal analysis pipeline failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Legal analysis failed: {exc}") from exc


@router.post("/query/validate")
def validate_query(request: QueryValidationRequest):
    """Fast, deterministic pre-flight validation before an expensive run."""
    query = request.query.strip()
    issues: List[Dict[str, str]] = []
    warnings: List[str] = []
    if len(query) < 8:
        issues.append(
            {
                "code": "query_too_short",
                "message": "Pertanyaan terlalu singkat untuk analisis yang dapat diverifikasi.",
            }
        )
    if query and not any(w in query.lower() for w in ("?", "apakah", "bagaimana", "berapa", "kapan", "sah", "boleh")):
        warnings.append(
            "Pertanyaan tidak memuat kata tanya; hasil hukum mungkin kurang terarah."
        )
    if query and len(query.split()) > 300:
        warnings.append("Pertanyaan sangat panjang; pertimbangkan memecah menjadi beberapa isu.")
    if request.as_of_date:
        try:
            date.fromisoformat(request.as_of_date[:10])
        except ValueError:
            issues.append(
                {
                    "code": "invalid_date",
                    "message": "Tanggal penelitian harus berformat YYYY-MM-DD.",
                }
            )
    return {
        "valid": not issues,
        "issues": issues,
        "warnings": warnings,
        "normalized_query": query,
        "suggested_depth": "comprehensive" if len(query) > 180 else "standard",
    }


@router.post("/plan")
def plan_legal_research(
    request: LegalAnalyzeRequest,
    legal_service: LegalIntelligenceService = Depends(get_legal_intelligence_service),
):
    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    try:
        analysis = legal_service.query_analyzer.analyze(
            query, request.history, as_of_date=request.as_of_date
        )
        plan = legal_service.planner.plan(
            query,
            analysis,
            depth=request.depth,
            max_subtasks=legal_service._budget(
                __import__("core.pipeline", fromlist=["ResearchDepth"]).ResearchDepth(
                    request.depth
                )
            )["max_subtasks"],
            source_restrictions=request.source_restrictions,
        )
        return {
            "query": query,
            "validation": validate_query(
                QueryValidationRequest(query=query, as_of_date=request.as_of_date)
            ),
            "query_analysis": analysis.model_dump(),
            "research_plan": plan.model_dump(),
            "stage_contracts": stage_plan(),
        }
    except Exception as exc:
        logger.exception("Legal research planning failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Planning failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------


@router.get("/documents")
def get_hierarchical_documents(
    q: Optional[str] = Query(default=None, max_length=300),
    instrument_type: Optional[str] = Query(default=None, max_length=40),
    year: Optional[int] = Query(default=None, ge=1800, le=2200),
    status: Optional[str] = Query(default=None, max_length=30),
    authority: Optional[str] = Query(default=None, max_length=60),
    institution: Optional[str] = Query(default=None, max_length=120),
    include_superseded: bool = Query(default=False),
    limit: int = Query(default=1000, ge=1, le=5000),
):
    store = get_hierarchical_store()
    nodes = []
    query_lower = (q or "").lower()
    for node in store.snapshot_nodes():
        if not include_superseded and node.metadata.get("is_current") is False:
            continue
        if instrument_type and node.instrument_type.lower() != instrument_type.lower():
            continue
        if year and node.year != year:
            continue
        if status and node.status.lower() != status.lower():
            continue
        if authority and node.source_authority.lower() != authority.lower():
            continue
        if institution and str(node.metadata.get("issuing_institution", "")).lower() != institution.lower():
            continue
        if query_lower:
            haystack = (
                f"{node.instrument_title} {node.article} {node.chapter} "
                f"{node.paragraph} {node.text} {node.full_citation()}"
            ).lower()
            if query_lower not in haystack:
                continue
        nodes.append(node.to_dict())
    stats = store.stats()
    return {
        "total_provisions": len(nodes),
        "corpus_stats": stats,
        "filters": {
            "types": sorted({n.instrument_type for n in store.snapshot_nodes()}),
            "years": sorted({n.year for n in store.snapshot_nodes()}),
            "statuses": sorted({n.status for n in store.snapshot_nodes()}),
            "authorities": sorted({n.source_authority for n in store.snapshot_nodes()}),
            "institutions": sorted(
                {
                    str(n.metadata.get("issuing_institution", ""))
                    for n in store.snapshot_nodes()
                    if n.metadata.get("issuing_institution")
                }
            ),
        },
        "documents": nodes[:limit],
        "truncated": len(nodes) > limit,
    }


@router.get("/documents/instruments")
def list_instruments():
    store = get_hierarchical_store()
    instruments: Dict[str, Dict[str, Any]] = {}
    for node in store.snapshot_nodes():
        entry = instruments.setdefault(
            node.instrument_id,
            {
                "instrument_id": node.instrument_id,
                "title": node.instrument_title,
                "type": node.instrument_type,
                "number": node.number,
                "year": node.year,
                "status": node.status,
                "source_url": node.source_url,
                "data_origin": node.metadata.get("data_origin", "seed"),
                "issuing_institution": node.metadata.get("issuing_institution", ""),
                "provision_count": 0,
                "chapters": set(),
                "articles": set(),
            },
        )
        entry["provision_count"] += 1
        if node.chapter:
            entry["chapters"].add(node.chapter)
        if node.article:
            entry["articles"].add(node.article)
    payload = []
    for entry in instruments.values():
        entry["chapters"] = sorted(entry["chapters"])
        entry["articles"] = sorted(entry["articles"])
        entry["chapter_count"] = len(entry["chapters"])
        entry["article_count"] = len(entry["articles"])
        payload.append(entry)
    return {"total_instruments": len(payload), "instruments": payload}


@router.get("/documents/hierarchy/{instrument_id}")
def get_instrument_hierarchy(instrument_id: str):
    store = get_hierarchical_store()
    hierarchy = store.get_instrument_hierarchy(instrument_id)
    if not hierarchy:
        raise HTTPException(status_code=404, detail="Instrument not found")
    return hierarchy


@router.get("/documents/compare")
def compare_documents(left: str, right: str):
    store = get_hierarchical_store()
    if left not in store.instruments or right not in store.instruments:
        raise HTTPException(status_code=404, detail="One or both instruments were not found")
    return store.compare_instruments(left, right)


@router.get("/documents/{node_id}")
def get_document_detail(node_id: str):
    store = get_hierarchical_store()
    detail = store.get_article_detail(node_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Provision not found")
    # Related graph facts (amendments, implementing regulations, precedents).
    # Article ids do not always equal graph node ids, so resolve at instrument
    # level first.
    graph = get_legal_graph()
    instrument_id = detail["node"].get("instrument_id")
    detail["graph"] = graph.check_validity_and_amendments(instrument_id)
    return detail


# ---------------------------------------------------------------------------
# Knowledge graph
# ---------------------------------------------------------------------------


@router.get("/graph")
def get_legal_knowledge_graph(
    relations: Optional[str] = Query(default=None, max_length=300),
    regulation_type: Optional[str] = Query(default=None, max_length=40),
    domain: Optional[str] = Query(default=None, max_length=60),
    include_inverse: bool = Query(default=False),
):
    graph = get_legal_graph()
    relation_types = None
    if relations:
        try:
            relation_types = {
                RelationType(item.strip().upper())
                for item in relations.split(",")
                if item.strip()
            }
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"Invalid relation type: {exc}") from exc
    if relations or regulation_type or domain:
        return graph.export_filtered(
            relation_types=relation_types,
            regulation_type=regulation_type,
            domain=domain,
            include_inverse=include_inverse,
        )
    payload = graph.export_graph_for_ui()
    payload["validation"] = graph.validate()
    return payload


@router.get("/graph/path")
def graph_shortest_path(source: str, target: str):
    path = get_legal_graph().shortest_path(source, target)
    if path is None:
        raise HTTPException(status_code=404, detail="No relationship path found")
    return path


@router.get("/graph/amendments/{node_id}")
def graph_amendment_chain(node_id: str):
    graph = get_legal_graph()
    if graph.get_node(node_id) is None:
        raise HTTPException(status_code=404, detail="Node not found")
    return {
        "amendment_chain": graph.amendment_chain(node_id),
        "validity": graph.check_validity_and_amendments(node_id),
    }


@router.get("/graph/nodes/{node_id}")
def graph_node_detail(node_id: str):
    graph = get_legal_graph()
    node = graph.get_node(node_id)
    if node is None:
        raise HTTPException(status_code=404, detail="Node not found")
    neighbors = [
        {"node": neighbor.to_dict(), "edge": edge.to_dict()}
        for neighbor, edge in graph.get_neighbors(node_id)
    ]
    return {
        "node": node.to_dict(),
        "neighbors": neighbors,
        "validity": graph.check_validity_and_amendments(node_id),
        "amendment_chain": graph.amendment_chain(node_id),
    }


@router.get("/graph/validate")
def graph_validate():
    return get_legal_graph().validate()


# ---------------------------------------------------------------------------
# Compliance
# ---------------------------------------------------------------------------

_MODE_QUERIES = {
    "scenario": "Analisis kepatuhan hukum dan potensi pelanggaran perundang-undangan Indonesia",
    "contract": "Analisis klausul kontrak berikut terhadap hukum perjanjian dan perlindungan konsumen Indonesia",
    "employment": "Analisis kepatuhan ketenagakerjaan Indonesia terhadap skenario berikut",
    "consumer": "Analisis kepatuhan perlindungan konsumen Indonesia terhadap skenario berikut",
    "business": "Analisis kepatuhan regulasi usaha Indonesia terhadap skenario berikut",
}


def _risk_level(result: Dict[str, Any], status: str) -> str:
    if result.get("assessment", {}).get("decision") == "conflicting":
        return "critical"
    if status == "dicabut":
        return "high"
    if result.get("verification", {}).get("evidence_status") in {"insufficient", "conflicting"}:
        return "medium"
    return "low"


def _build_risks(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    sources = result.get("sources", [])
    verification = result.get("verification", {}) or {}
    assessment = result.get("assessment", {}) or {}
    risks: List[Dict[str, Any]] = []
    for conflict in verification.get("source_conflicts", []) or []:
        risks.append(
            {
                "level": "critical",
                "description": conflict.get("description", "Konflik peraturan terdeteksi."),
                "provision": conflict.get("newer_provision")
                or conflict.get("older_provision"),
                "evidence_ids": [],
                "explanation": "Sumber hukum yang relevan saling bertentangan.",
                "confidence": "medium",
                "verification_status": "verified_conflict",
                "recommended_next_step": (
                    "Lakukan analisis hierarki dan asas lex posterior sebelum "
                    "menentukan ketentuan yang berlaku."
                ),
            }
        )
    for source in sources:
        status = str(source.get("status", "")).lower()
        if status in {"dicabut", "revoked"}:
            risks.append(
                {
                    "level": "high",
                    "description": "Ketentuan yang dirujuk telah dicabut.",
                    "provision": source.get("citation"),
                    "evidence_ids": [source.get("doc_id")],
                    "explanation": (
                        "Peraturan dicabut tidak boleh dijadikan dasar kepatuhan "
                        "saat ini tanpa ketentuan peralihan."
                    ),
                    "confidence": "high",
                    "verification_status": "temporal_warning",
                    "recommended_next_step": "Gunakan peraturan pengganti yang berlaku.",
                }
            )
    for issue in assessment.get("missing_issues", []) or []:
        risks.append(
            {
                "level": "medium",
                "description": f"Bukti belum memadai untuk isu: {issue}.",
                "provision": None,
                "evidence_ids": [],
                "explanation": (
                    "Ketiadaan bukti bukan berarti tidak ada kewajiban hukum."
                ),
                "confidence": "low",
                "verification_status": "insufficient_evidence",
                "recommended_next_step": "Perluas riset atau konsultasikan sumber resmi.",
            }
        )
    if not risks:
        risks.append(
            {
                "level": "informational",
                "description": "Tidak ada risiko yang dapat diverifikasi dari korpus.",
                "provision": None,
                "evidence_ids": [s.get("doc_id") for s in sources[:5]],
                "explanation": "Ketiadaan temuan bukan jaminan kepatuhan.",
                "confidence": "low",
                "verification_status": "limited_corpus",
                "recommended_next_step": "Lakukan due diligence pada teks resmi.",
            }
        )
    return risks


@router.post("/compliance")
def check_compliance(
    request: ComplianceCheckRequest,
    legal_service: LegalIntelligenceService = Depends(get_legal_intelligence_service),
):
    """Analyze a scenario or contract clause for statutory compliance risks."""
    scenario = request.scenario_text.strip()
    clauses = "\n".join(
        f"- {c.strip()}" for c in (request.contract_clauses or []) if c.strip()
    )
    query = f"{_MODE_QUERIES.get(request.mode, _MODE_QUERIES['scenario'])}:\n{scenario}"
    if clauses:
        query += f"\n\nKlausul kontrak:\n{clauses}"
    try:
        result = legal_service.analyze_legal_question(
            query=query,
            as_of_date=request.as_of_date,
            research_depth="comprehensive",
            domains=request.target_domains or [],
        )
        risks = _build_risks(result)
        return {
            "mode": request.mode,
            "scenario": scenario,
            "compliance_opinion": result.get("answer"),
            "structured_output": result.get("structured_output"),
            "verification": result.get("verification"),
            "assessment": result.get("assessment"),
            "temporal_verification": result.get("temporal_verification"),
            "applicable_sources": result.get("sources"),
            "risks": risks,
            "risk_summary": {
                level: sum(1 for r in risks if r["level"] == level)
                for level in ("critical", "high", "medium", "low", "informational")
            },
            "evidence": result.get("evidence"),
            "traces": result.get("traces"),
            "disclaimer": result.get("disclaimer"),
        }
    except Exception as exc:
        logger.exception("Compliance check failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Compliance check failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Benchmark
# ---------------------------------------------------------------------------


@router.post("/benchmark/run")
def run_benchmark(
    request: BenchmarkRunRequest = BenchmarkRunRequest(),
    legal_service: LegalIntelligenceService = Depends(get_legal_intelligence_service),
):
    try:
        evaluator = BenchmarkEvaluator(legal_service=legal_service)
        return evaluator.run_benchmark(
            max_samples=request.max_samples,
            baseline_run_id=request.baseline_run_id,
        )
    except Exception as exc:
        logger.exception("Benchmark run failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Benchmark run failed: {exc}") from exc


@router.get("/benchmark/history")
def benchmark_history(limit: int = Query(default=20, ge=1, le=100)):
    return {
        "runs": BenchmarkEvaluator(legal_service=None).list_runs(limit=limit),
        "baseline_policy": {
            "metrics": ["recall_at_k", "mrr", "citation_precision", "abstention_accuracy"],
            "default_threshold": 0.05,
        },
    }


@router.get("/benchmark/compare")
def benchmark_compare(left: str, right: str):
    comparison = BenchmarkEvaluator(legal_service=None).compare_runs(left, right)
    if comparison is None:
        raise HTTPException(status_code=404, detail="One or both runs were not found")
    return comparison


@router.get("/benchmark/{run_id}")
def benchmark_run_detail(run_id: str):
    run = BenchmarkEvaluator(legal_service=None).get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Benchmark run not found")
    return run


# ---------------------------------------------------------------------------
# Platform read endpoints
# ---------------------------------------------------------------------------


@router.get("/overview")
def platform_overview():
    return get_platform_service().overview()


@router.get("/sources")
def platform_sources():
    return get_platform_service().data_sources()


@router.get("/monitoring")
def platform_monitoring():
    payload = get_platform_service().monitoring()
    payload["stage_contracts"] = stage_plan()
    return payload


@router.get("/models")
def platform_models():
    from services.model_registry import get_model_registry

    return get_model_registry().snapshot()


@router.get("/pipeline/stages")
def pipeline_stages():
    return {"stages": stage_plan()}


@router.get("/health")
def legal_health():
    return get_platform_service().dependencies()