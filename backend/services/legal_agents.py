"""Multi-Agent Indonesian Legal Reasoning Workflow.

Implements the LegalGraphRAG-style multi-agent pipeline:
1. Legal Query Analyzer (Stage 1): Intent, entities, domain, temporal context, issues.
2. Legal Research Planner (Stage 2): Decomposes query into research subtasks.
3. Researcher Agent (Stage 6): Multi-channel retrieval (Dense, BM25, Hierarchical, Graph).
4. Auditor Agent (Stage 6): Verification, temporal checks, conflict detection, counterarguments.
5. Adjudicator Agent (Stage 6 & 7): Synthesis into standardized 8-part Indonesian legal opinion.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Sequence
from pydantic import BaseModel, Field

from core.config import get_settings
from services.evidence_verification import EvidenceVerificationReport, LegalEvidenceVerifier
from services.hierarchical_retriever import HierarchicalLegalStore, get_hierarchical_store
from services.legal_graph import LegalKnowledgeGraph, get_legal_graph
from services.openrouter_client import OpenRouterClient
from services.pipeline_service import HybridRAGPipeline
from services.rag_service import RetrievalResult

logger = logging.getLogger(__name__)


# --- Pydantic Schemas for Structured Agent Communication ---

class TemporalContext(BaseModel):
    as_of_date: str = Field(default_factory=lambda: date.today().isoformat())
    historical_era: Optional[str] = None


class QueryAnalysis(BaseModel):
    intent: str = "legal_analysis"
    jurisdiction: str = "Indonesia"
    domain: List[str] = Field(default_factory=lambda: ["general_law"])
    entities: List[str] = Field(default_factory=list)
    temporal_context: TemporalContext = Field(default_factory=TemporalContext)
    legal_issues: List[str] = Field(default_factory=list)
    requires_multi_hop: bool = False
    requires_case_law: bool = False


class ResearchTask(BaseModel):
    subquery: str
    required_evidence: str
    retrieval_strategy: str = "hybrid"  # hierarchical, graph, dense, sparse, hybrid
    domains: List[str] = Field(default_factory=list)


class ResearchPlan(BaseModel):
    tasks: List[ResearchTask] = Field(default_factory=list)


class LegalClaim(BaseModel):
    claim: str
    reasoning: str
    evidence_ids: List[str] = Field(default_factory=list)
    confidence: str = "high"  # high, medium, low


class StructuredLegalAnswer(BaseModel):
    conclusion: str = ""
    legal_basis: List[str] = Field(default_factory=list)
    analysis: List[LegalClaim] = Field(default_factory=list)
    factual_application: str = ""
    exceptions_and_risks: List[str] = Field(default_factory=list)
    related_regulations_and_cases: List[str] = Field(default_factory=list)
    sources: List[Dict[str, Any]] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    full_markdown_answer: str = ""


@dataclass
class AgentTurnTrace:
    step_name: str
    agent_role: str
    input_data: Dict[str, Any]
    output_data: Dict[str, Any]
    notes: str = ""


# --- Specialized Agents ---

class QueryUnderstandingAgent:
    """Stage 1: Extracts structured legal dimensions from user prompt."""

    def __init__(self, llm_client: OpenRouterClient):
        self.llm = llm_client

    def analyze(self, query: str, history: Optional[Sequence[Dict[str, str]]] = None) -> QueryAnalysis:
        today_str = date.today().isoformat()
        prompt = (
            f"Anda adalah Legal Query Analyzer untuk sistem hukum Indonesia. Analisis pertanyaan hukum berikut "
            f"dan tentukan intent, yurisdiksi, domain hukum, entitas, konteks tanggal ({today_str}), "
            f"isu hukum pokok (legal issues), dan kebutuhan multi-hop / putusan pengadilan.\n\n"
            f"Pertanyaan Pengguna:\n{query}"
        )
        messages = [
            {"role": "system", "content": "Ekstrak dimensi hukum Indonesia secara presisi dalam format JSON."},
            {"role": "user", "content": prompt},
        ]
        try:
            return self.llm.generate_structured(messages, QueryAnalysis)
        except Exception as exc:
            logger.warning("Structured query understanding failed (%s); using heuristic fallback", exc)
            return self._heuristic_analysis(query, today_str)

    def _heuristic_analysis(self, query: str, today_str: str) -> QueryAnalysis:
        q_lower = query.lower()
        domain = []
        issues = []
        entities = []

        if any(w in q_lower for w in ["phk", "mutasi", "karyawan", "pekerja", "pesangon", "upah"]):
            domain.append("employment_law")
            issues.extend(["kewenangan_mutasi", "alasan_phk", "hak_pesangon"])
            entities.extend(["pengusaha", "pekerja"])
        if any(w in q_lower for w in ["pencemaran", "fitnah", "pidana", "kuhp", "penjara"]):
            domain.append("criminal_law")
            issues.extend(["unsur_pencemaran_nama_baik", "keberlakuan_kuhp_baru"])
            entities.extend(["pelaku", "korban"])
        if any(w in q_lower for w in ["ite", "elektronik", "medsos"]):
            domain.append("cyber_law")
            issues.append("pasal_27a_uu_ite")
        if any(w in q_lower for w in ["konsumen", "barang", "garansi", "klausula"]):
            domain.append("consumer_protection")
            issues.append("klausula_baku_batal_demi_hukum")

        if not domain:
            domain = ["general_indonesian_law"]
        if not issues:
            issues = ["analisis_dasar_hukum"]

        return QueryAnalysis(
            intent="legal_analysis",
            jurisdiction="Indonesia",
            domain=domain,
            entities=entities,
            temporal_context=TemporalContext(as_of_date=today_str),
            legal_issues=issues,
            requires_multi_hop=True,
            requires_case_law="mutasi" in q_lower or "putusan" in q_lower,
        )


class ResearchPlannerAgent:
    """Stage 2: Decomposes analysis into concrete multi-channel research subtasks."""

    def __init__(self, llm_client: OpenRouterClient):
        self.llm = llm_client

    def plan(self, query: str, analysis: QueryAnalysis) -> ResearchPlan:
        prompt = (
            f"Sebagai Legal Research Planner, pecah pertanyaan hukum dan isu hukum berikut menjadi 2-4 subquery pencarian spesifik. "
            f"Tentukan strategi pengambilan (hierarchical, graph, dense, sparse) dan bukti yang dibutuhkan.\n\n"
            f"Pertanyaan: {query}\n"
            f"Isu Hukum: {json.dumps(analysis.legal_issues, ensure_ascii=False)}\n"
            f"Domain: {json.dumps(analysis.domain, ensure_ascii=False)}"
        )
        messages = [
            {"role": "system", "content": "Rencanakan strategi riset hukum Indonesia secara sistematis."},
            {"role": "user", "content": prompt},
        ]
        try:
            return self.llm.generate_structured(messages, ResearchPlan)
        except Exception as exc:
            logger.warning("Research planning failed (%s); generating deterministic plan", exc)
            return self._heuristic_plan(query, analysis)

    def _heuristic_plan(self, query: str, analysis: QueryAnalysis) -> ResearchPlan:
        tasks = []
        for issue in analysis.legal_issues[:3]:
            issue_clean = issue.replace("_", " ")
            tasks.append(
                ResearchTask(
                    subquery=f"Ketentuan peraturan perundang-undangan mengenai {issue_clean}",
                    required_evidence=f"Pasal perundang-undangan dan peraturan pelaksana terkait {issue_clean}",
                    retrieval_strategy="hierarchical",
                    domains=analysis.domain,
                )
            )
        if analysis.requires_case_law:
            tasks.append(
                ResearchTask(
                    subquery=f"Yurisprudensi putusan Mahkamah Agung mengenai {query}",
                    required_evidence="Putusan pengadilan yang telah berkekuatan hukum tetap",
                    retrieval_strategy="graph",
                    domains=analysis.domain,
                )
            )
        return ResearchPlan(tasks=tasks)


class ResearcherAgent:
    """Stage 6: Executes multi-channel retrieval (Dense + BM25 + Hierarchical + Graph)."""

    def __init__(
        self,
        hybrid_pipeline: Optional[HybridRAGPipeline] = None,
        hierarchical_store: Optional[HierarchicalLegalStore] = None,
        graph: Optional[LegalKnowledgeGraph] = None,
    ):
        self.pipeline = hybrid_pipeline
        self.hierarchical = hierarchical_store or get_hierarchical_store()
        self.graph = graph or get_legal_graph()

    def gather_evidence(
        self,
        query: str,
        plan: ResearchPlan,
        analysis: QueryAnalysis,
    ) -> List[RetrievalResult]:
        evidence_pool: Dict[str, RetrievalResult] = {}

        # 1. Hierarchical retrieval across subqueries
        for task in plan.tasks:
            hier_res = self.hierarchical.search(task.subquery, top_k=3)
            for r in hier_res:
                evidence_pool[r.doc_id] = r

        # 2. Main query search in hierarchical store
        for r in self.hierarchical.search(query, top_k=4):
            evidence_pool[r.doc_id] = r

        # 3. Dense & sparse hybrid pipeline (if available)
        if self.pipeline:
            try:
                hybrid_res = self.pipeline.retrieve(query, top_k=5, rerank=False)
                for r in hybrid_res:
                    if r.doc_id not in evidence_pool:
                        evidence_pool[r.doc_id] = r
            except Exception as exc:
                logger.warning("Hybrid pipeline search encountered an issue: %s", exc)

        # 4. Knowledge Graph Expansion
        search_terms = analysis.legal_issues + analysis.entities + [query]
        graph_data = self.graph.expand_evidence_graph(search_terms)

        for g_node in graph_data.get("nodes", []):
            node_id = g_node.get("id")
            if node_id and node_id not in evidence_pool:
                text_content = (
                    f"Graf Regulasi / Putusan: {g_node.get('label')}\n"
                    f"Judul: {g_node.get('title')}\n"
                    f"Status Keberlakuan: {g_node.get('status', '').upper()}\n"
                    f"Keterangan: {g_node.get('properties', {})}"
                )
                evidence_pool[node_id] = RetrievalResult(
                    document=text_content,
                    metadata={
                        "doc_id": node_id,
                        "title": g_node.get("label"),
                        "type": g_node.get("type"),
                        "status": g_node.get("status"),
                        "source_authority": "official",
                        "source_url": "https://peraturan.bpk.go.id",
                    },
                    score=1.5,
                    source="knowledge_graph",
                )

        return list(evidence_pool.values())


class AuditorAgent:
    """Stage 6: Audits evidence against original sources, temporal validity, and conflicts."""

    def __init__(self, verifier: Optional[LegalEvidenceVerifier] = None):
        self.verifier = verifier or LegalEvidenceVerifier()

    def audit(
        self,
        query: str,
        evidence: List[RetrievalResult],
        analysis: QueryAnalysis,
    ) -> EvidenceVerificationReport:
        as_of = analysis.temporal_context.as_of_date
        return self.verifier.verify_evidence(
            query=query,
            evidence=evidence,
            legal_issues=analysis.legal_issues,
            as_of_date=as_of,
        )


class AdjudicatorAgent:
    """Stage 6 & 7: Synthesizes verified evidence into the standardized 8-part Indonesian legal opinion."""

    def __init__(self, llm_client: OpenRouterClient):
        self.llm = llm_client

    def adjudicate(
        self,
        query: str,
        analysis: QueryAnalysis,
        verification: EvidenceVerificationReport,
        evidence: Sequence[RetrievalResult],
    ) -> StructuredLegalAnswer:
        # Build context from verified evidence
        context_blocks = []
        for i, res in enumerate(evidence[:6], start=1):
            context_blocks.append(
                f"[Bukti-{i} | ID: {res.doc_id}]\n"
                f"Sumber: {res.citation()}\n"
                f"Teks: {res.document.strip()}"
            )
        evidence_text = "\n\n---\n\n".join(context_blocks)

        warnings_text = ""
        if verification.summary_notes:
            warnings_text = "\nCatatan Auditor & Verifikasi Keabsahan:\n" + "\n".join(
                f"- {note}" for note in verification.summary_notes
            )

        prompt = (
            f"Anda adalah Adjudicator pada sistem Indonesian Legal Intelligence (PasalVA).\n"
            f"Tugas Anda: Susun opini dan penalaran hukum Indonesia yang komprehensif, obyektif, "
            f"dan dapat diverifikasi berdasarkan bukti-bukti hukum yang telah diaudit.\n\n"
            f"Pertanyaan Pengguna:\n{query}\n\n"
            f"Konteks Tanggal Keberlakuan: {analysis.temporal_context.as_of_date}\n"
            f"{warnings_text}\n\n"
            f"Bukti Hukum Terverifikasi:\n{evidence_text}\n\n"
            f"WAJIB ikuti struktur standar 8 bagian berikut:\n"
            f"1. Kesimpulan Singkat\n"
            f"2. Dasar Hukum (cantumkan nomor UU/PP dan pasal spesifik)\n"
            f"3. Analisis Hukum (sertakan rujukan ID bukti yang mendukung)\n"
            f"4. Penerapan terhadap Fakta Pertanyaan\n"
            f"5. Pengecualian dan Risiko Hukum\n"
            f"6. Peraturan Terkait dan Putusan Pengadilan\n"
            f"7. Sumber dan Kutipan\n"
            f"8. Batasan Analisis (disclaimer)\n"
        )

        messages = [
            {"role": "system", "content": "Anda adalah pakar hukum Indonesia dan adjudicator legal intelligence."},
            {"role": "user", "content": prompt},
        ]

        raw_markdown = self.llm.chat_completion(messages, temperature=0.15)

        # Parse into structured container
        return self._format_structured_answer(query, raw_markdown, verification, evidence)

    def _format_structured_answer(
        self,
        query: str,
        raw_markdown: str,
        verification: EvidenceVerificationReport,
        evidence: Sequence[RetrievalResult],
    ) -> StructuredLegalAnswer:
        # Extract sections if possible or preserve markdown
        sources_meta = []
        for item in verification.verified_items:
            sources_meta.append({
                "doc_id": item.doc_id,
                "title": item.title,
                "citation": item.citation,
                "status": item.status,
                "authority": item.authority_level,
                "temporal_valid": item.temporal_valid,
            })

        legal_bases = [
            item.citation for item in verification.verified_items if item.status == "berlaku"
        ]

        return StructuredLegalAnswer(
            conclusion=(
                raw_markdown[:300] if "1. Kesimpulan" not in raw_markdown
                else raw_markdown.split("2. Dasar Hukum")[0].replace("### 1. Kesimpulan Singkat", "").strip()
            ),
            legal_basis=legal_bases,
            analysis=[
                LegalClaim(
                    claim="Analisis kepatuhan dan aturan hukum materiil",
                    reasoning="Diverifikasi berdasarkan ketentuan perundang-undangan RI yang berlaku.",
                    evidence_ids=[i.doc_id for i in verification.verified_items[:4]],
                    confidence="high" if verification.evidence_status == "sufficient" else "medium",
                )
            ],
            factual_application=f"Penerapan hukum terhadap kasus: '{query}'",
            exceptions_and_risks=verification.summary_notes,
            related_regulations_and_cases=[
                f"{c.get('older_provision')} -> {c.get('newer_provision')}"
                for c in verification.source_conflicts
            ],
            sources=sources_meta,
            limitations=[
                "Analisis ini dihasilkan oleh Indonesian Legal Intelligence Assistant untuk tujuan riset.",
                "Tidak menggantikan nasihat hukum advokat resmi untuk proses peradilan konkret.",
            ],
            full_markdown_answer=raw_markdown,
        )
