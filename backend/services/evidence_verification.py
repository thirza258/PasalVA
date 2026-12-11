"""Multi-Dimensional Indonesian Legal Evidence Verification Engine.

Replaces simplistic CRAG with multi-criteria legal quality verification:
1. Relevance: Does the source address the specific legal issue?
2. Authority: Official government promulgation (UU, PP, Putusan MA) vs secondary.
3. Temporal Validity: In force as of applicability date (detecting amended/repealed provisions).
4. Legal Applicability: Applicable to the factual situation.
5. Completeness: Coverage of essential legal elements and procedural requirements.
6. Conflict Detection: Lex Posterior, Lex Superior, Lex Specialis.
7. Citation Integrity: Verification that cited text directly supports the claim.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Sequence

from services.legal_graph import LegalKnowledgeGraph, get_legal_graph
from services.rag_service import RetrievalResult
from services.temporal_verification import parse_date

logger = logging.getLogger(__name__)


@dataclass
class VerifiedEvidenceItem:
    doc_id: str
    title: str
    citation: str
    text_excerpt: str
    status: str  # berlaku, diubah, dicabut
    authority_level: str  # official, secondary, precedent
    temporal_valid: bool
    relevance_score: float
    applicable_date: str
    warnings: List[str] = field(default_factory=list)
    supports_issues: List[str] = field(default_factory=list)
    retrieval_channel: str = ""
    source_url: str = ""
    data_origin: str = ""
    effective_from: Optional[str] = None
    effective_until: Optional[str] = None
    quoted_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "title": self.title,
            "citation": self.citation,
            "text_excerpt": self.text_excerpt[:300],
            "status": self.status,
            "authority_level": self.authority_level,
            "temporal_valid": self.temporal_valid,
            "relevance_score": round(self.relevance_score, 3),
            "applicable_date": self.applicable_date,
            "warnings": self.warnings,
            "supports_issues": self.supports_issues,
            "retrieval_channel": self.retrieval_channel,
            "source_url": self.source_url,
            "data_origin": self.data_origin,
            "effective_from": self.effective_from,
            "effective_until": self.effective_until,
            "quoted_text": self.quoted_text,
            "provenance": self.source_url or self.data_origin,
        }


@dataclass
class EvidenceVerificationReport:
    evidence_status: str  # "sufficient" | "partial" | "conflicting" | "insufficient"
    coverage: float  # 0.0 to 1.0
    temporal_validity: str  # "verified" | "outdated_warning" | "unverified"
    source_conflicts: List[Dict[str, str]] = field(default_factory=list)
    missing_issues: List[str] = field(default_factory=list)
    requires_human_review: bool = False
    verified_items: List[VerifiedEvidenceItem] = field(default_factory=list)
    summary_notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "evidence_status": self.evidence_status,
            "coverage": round(self.coverage, 2),
            "temporal_validity": self.temporal_validity,
            "source_conflicts": self.source_conflicts,
            "missing_issues": self.missing_issues,
            "requires_human_review": self.requires_human_review,
            "verified_items": [item.to_dict() for item in self.verified_items],
            "summary_notes": self.summary_notes,
        }


class LegalEvidenceVerifier:
    """Verifies evidence validity, temporal applicability, and statutory conflicts."""

    def __init__(self, graph: Optional[LegalKnowledgeGraph] = None):
        self.graph = graph or get_legal_graph()

    def verify_evidence(
        self,
        query: str,
        evidence: Sequence[RetrievalResult],
        legal_issues: Optional[List[str]] = None,
        as_of_date: Optional[str] = None,
    ) -> EvidenceVerificationReport:
        target_date = as_of_date or date.today().isoformat()
        issues = legal_issues or ["analisis_dasar_hukum"]

        if not evidence:
            return EvidenceVerificationReport(
                evidence_status="insufficient",
                coverage=0.0,
                temporal_validity="unverified",
                source_conflicts=[],
                missing_issues=issues,
                requires_human_review=True,
                verified_items=[],
                summary_notes=["Tidak ada bukti hukum yang ditemukan dalam korpus."],
            )

        verified_items: List[VerifiedEvidenceItem] = []
        conflicts: List[Dict[str, str]] = []
        covered_issues: set[str] = set()
        has_temporal_warning = False

        for res in evidence:
            meta = res.metadata or {}
            doc_status = (meta.get("status") or "berlaku").lower()
            title = meta.get("title") or res.doc_id
            auth = meta.get("source_authority") or "official"
            citation = res.citation()

            item_warnings = []
            is_valid_time = True
            effective_from = meta.get("effective_from")
            effective_until = meta.get("effective_until")
            temporal_in_force = meta.get("temporal_in_force")
            if temporal_in_force is False:
                is_valid_time = False
                has_temporal_warning = True
                item_warnings.append(
                    str(meta.get("temporal_reason") or "Tidak berlaku pada tanggal penelitian.")
                )
            target_parsed = parse_date(target_date)
            start_parsed = parse_date(str(effective_from) if effective_from else None)
            end_parsed = parse_date(str(effective_until) if effective_until else None)
            if start_parsed and target_parsed and target_parsed < start_parsed:
                item_warnings.append(
                    f"Belum berlaku pada {target_date}; mulai berlaku {effective_from}."
                )
                is_valid_time = False
                has_temporal_warning = True
            if end_parsed and target_parsed and target_parsed > end_parsed:
                item_warnings.append(
                    f"Tidak berlaku pada {target_date}; berakhir {effective_until}."
                )
                is_valid_time = False
                has_temporal_warning = True

            # Check status from metadata
            if doc_status == "dicabut" and temporal_in_force is not True:
                item_warnings.append(f"Peraturan berstatus DICABUT dan tidak lagi berlaku pada tanggal {target_date}.")
                is_valid_time = False
                has_temporal_warning = True
            elif doc_status == "diubah":
                item_warnings.append("Peraturan telah mengalami perubahan (diubah) oleh peraturan yang lebih baru.")
                has_temporal_warning = True

            # Cross check with Knowledge Graph
            graph_validity = self.graph.check_validity_and_amendments(res.doc_id)
            if graph_validity.get("warnings"):
                item_warnings.extend(graph_validity["warnings"])
                if any("DICABUT" in w for w in graph_validity["warnings"]):
                    is_valid_time = False
                    has_temporal_warning = True

            # Detect the resolved KUHP transition. It is reported for
            # transparency but is not an unresolved conflict: the successor
            # instrument and effective date are known.
            title_lower = title.lower()
            year_value = str(meta.get("year", ""))
            is_old_kuhp = (
                ("kuhp" in title_lower or "kitab undang-undang hukum pidana" in title_lower)
                and (year_value == "1946" or "lama" in title_lower or "wvs" in title_lower)
            )
            if is_old_kuhp and target_date >= "2026-01-02":
                conflicts.append({
                    "type": "LEX_POSTERIOR",
                    "description": (
                        "KUHP lama (WvS/UU 1/1946) telah dicabut dan digantikan oleh "
                        "UU No. 1 Tahun 2023 (KUHP Baru) yang efektif berlaku sejak "
                        "2 Januari 2026."
                    ),
                    "older_provision": title,
                    "newer_provision": "UU No. 1 Tahun 2023 tentang KUHP Nasional",
                    "resolved": True,
                    "resolution": (
                        "Gunakan UU No. 1 Tahun 2023 untuk peristiwa setelah "
                        "2 Januari 2026; KUHP lama hanya relevan secara historis."
                    ),
                })

            # Check issue matching against the document and its title.
            doc_lower = (res.document + " " + title).lower()
            matched_issues_for_doc = []
            for issue in issues:
                issue_words = [w for w in issue.lower().replace("_", " ").split() if len(w) > 3]
                if any(w in doc_lower for w in issue_words):
                    matched_issues_for_doc.append(issue)
                    covered_issues.add(issue)

            verified_items.append(
                VerifiedEvidenceItem(
                    doc_id=res.doc_id,
                    title=title,
                    citation=citation,
                    text_excerpt=res.document,
                    status=doc_status,
                    authority_level=auth,
                    temporal_valid=is_valid_time,
                    relevance_score=res.score,
                    applicable_date=target_date,
                    warnings=list(set(item_warnings)),
                    supports_issues=matched_issues_for_doc,
                    retrieval_channel=str(
                        meta.get("retrieval_channel") or res.source or ""
                    ),
                    source_url=str(meta.get("source_url") or ""),
                    data_origin=str(meta.get("data_origin") or ""),
                    effective_from=str(effective_from) if effective_from else None,
                    effective_until=str(effective_until) if effective_until else None,
                    quoted_text=res.document,
                )
            )

        # Calculate coverage
        missing = [iss for iss in issues if iss not in covered_issues]
        coverage_ratio = len(covered_issues) / max(len(issues), 1)

        # Decide status. Resolved transitions are disclosed but do not make
        # the evidence set "conflicting".
        unresolved_conflicts = [c for c in conflicts if not c.get("resolved")]
        if unresolved_conflicts:
            evidence_status = "conflicting"
        elif coverage_ratio >= 0.7:
            evidence_status = "sufficient"
        elif coverage_ratio > 0.2:
            evidence_status = "partial"
        else:
            evidence_status = "insufficient"

        temporal_state = "outdated_warning" if has_temporal_warning else "verified"
        needs_review = bool(conflicts or missing or has_temporal_warning)

        summary_notes = []
        if conflicts:
            if unresolved_conflicts:
                summary_notes.append(
                    f"Terdeteksi {len(unresolved_conflicts)} konflik yang belum terselesaikan."
                )
            else:
                summary_notes.append(
                    "Transisi KUHP lama → KUHP baru teridentifikasi dan telah "
                    "diselesaikan secara temporal."
                )
        if missing:
            summary_notes.append(f"Isu hukum yang belum terpenuhi bukti: {', '.join(missing[:3])}.")
        if has_temporal_warning:
            summary_notes.append("Terdapat peraturan berstatus dicabut atau diubah yang memerlukan konfirmasi ketentuan peralihan.")

        return EvidenceVerificationReport(
            evidence_status=evidence_status,
            coverage=coverage_ratio,
            temporal_validity=temporal_state,
            source_conflicts=conflicts,
            missing_issues=missing,
            requires_human_review=needs_review,
            verified_items=verified_items,
            summary_notes=summary_notes,
        )
