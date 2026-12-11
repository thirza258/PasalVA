"""Richer CRAG evidence assessment for legal research.

The original evaluator returned correct/ambiguous/incorrect from a single
reranker score. Reranker probabilities are not calibrated probabilities of
legal correctness, so this service combines independent, inspectable signals:

* query relevance (relative reranker/fusion scores),
* issue and evidence coverage,
* source authority,
* temporal validity,
* citation completeness,
* contradictions and retrieval diversity.

The three outcomes are ``sufficient``, ``insufficient`` and ``conflicting``.
Only ``sufficient`` may continue to a definitive legal conclusion.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Sequence

from core.config import get_settings
from services.legal_graph import LegalKnowledgeGraph
from services.rag_service import RetrievalResult
from services.temporal_verification import TemporalReport

OFFICIAL_TYPES = {"UU", "UUD", "PP", "PERPRES", "PERMEN", "PUTUSAN_MA", "PUTUSAN_MK"}


@dataclass
class EvidenceDimension:
    name: str
    score: float
    weight: float
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "score": round(self.score, 3),
            "weight": self.weight,
            "notes": self.notes,
        }


@dataclass
class EvidenceAssessment:
    decision: str  # sufficient, insufficient, conflicting
    overall_score: float
    dimensions: List[EvidenceDimension]
    covered_issues: List[str]
    missing_issues: List[str]
    conflicts: List[Dict[str, Any]]
    warnings: List[str] = field(default_factory=list)
    corrective_queries: List[str] = field(default_factory=list)
    calibrated: bool = False
    calibration_note: str = (
        "Skor reranker bukan probabilitas kalibrasi kebenaran hukum; ambang "
        "dikalibrasi pada ILR-Bench, bukan ditafsirkan sebagai kepastian."
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decision": self.decision,
            "overall_score": round(self.overall_score, 3),
            "dimensions": [d.to_dict() for d in self.dimensions],
            "covered_issues": self.covered_issues,
            "missing_issues": self.missing_issues,
            "conflicts": self.conflicts,
            "warnings": self.warnings,
            "corrective_queries": self.corrective_queries,
            "calibrated": self.calibrated,
            "calibration_note": self.calibration_note,
        }


class LegalEvidenceAssessor:
    """Combines legal evidence signals into an actionable retrieval verdict."""

    def __init__(self, graph: LegalKnowledgeGraph | None = None):
        self.settings = get_settings()
        self.graph = graph

    def assess(
        self,
        query: str,
        results: Sequence[RetrievalResult],
        *,
        legal_issues: Sequence[str],
        temporal: TemporalReport,
        conflicts: Sequence[Dict[str, Any]] = (),
    ) -> EvidenceAssessment:
        if not results:
            return EvidenceAssessment(
                decision="insufficient",
                overall_score=0.0,
                dimensions=[],
                covered_issues=[],
                missing_issues=list(legal_issues),
                conflicts=[
                    conflict for conflict in conflicts if not conflict.get("resolved")
                ],
                warnings=["Tidak ada bukti hukum yang ditemukan."],
                corrective_queries=[query],
            )

        corpus = " ".join(
            f"{r.document} {r.metadata.get('title', '')} {r.citation()}".lower()
            for r in results
        )
        covered: List[str] = []
        missing: List[str] = []
        for issue in legal_issues:
            keywords = [
                w
                for w in issue.lower().replace("_", " ").split()
                if len(w) > 3 and w not in {"yang", "untuk", "dengan", "dalam"}
            ]
            if any(k in corpus for k in keywords):
                covered.append(issue)
            else:
                missing.append(issue)

        coverage = len(covered) / max(len(legal_issues), 1)
        relevance = self._relevance_score(results)
        authority = self._authority_score(results)
        citation_quality = self._citation_score(results)
        temporal_score = self._temporal_score(temporal)
        channel_diversity = self._diversity_score(results)

        # A revoked provision appearing alongside its replacement is a
        # temporal transition, not necessarily a live conflict. Only explicit
        # contradictions or unresolved statutory conflicts should abstain.
        unresolved_conflicts = [
            conflict for conflict in conflicts if not conflict.get("resolved")
        ]
        conflicting = bool(unresolved_conflicts)

        dimensions = [
            EvidenceDimension("relevance", relevance, 0.22, self._relevance_notes(results)),
            EvidenceDimension("coverage", coverage, 0.24, [f"{len(covered)}/{len(legal_issues)} isu tercakup"]),
            EvidenceDimension("authority", authority, 0.18, self._authority_notes(results)),
            EvidenceDimension("temporal_validity", temporal_score, 0.16, temporal.warnings),
            EvidenceDimension("citation_completeness", citation_quality, 0.10, self._citation_notes(results)),
            EvidenceDimension("retrieval_diversity", channel_diversity, 0.10, []),
        ]
        overall = sum(d.score * d.weight for d in dimensions)

        warnings: List[str] = []
        if len(results) < self.settings.CRAG_MIN_DIVERSITY:
            warnings.append("Jumlah bukti di bawah ambang keragaman minimum.")
        if authority < self.settings.CRAG_MINIMUM_AUTHORITY:
            warnings.append("Sumber sekunder mendominasi; otoritas hukum rendah.")
        if temporal_score < 0.5:
            warnings.append("Keabsahan temporal bukti bermasalah pada tanggal penelitian.")

        if conflicting:
            decision = "conflicting"
        elif (
            coverage >= self.settings.CRAG_SUFFICIENT_COVERAGE
            and overall >= 0.50
            and temporal_score >= 0.5
        ):
            decision = "sufficient"
        else:
            decision = "insufficient"

        corrective: List[str] = []
        if decision != "sufficient":
            for issue in missing[:3]:
                corrective.append(issue.replace("_", " "))
            if not corrective:
                corrective.append(query)
            if authority < self.settings.CRAG_MINIMUM_AUTHORITY:
                corrective.append(f"{query} peraturan perundang-undangan resmi")

        return EvidenceAssessment(
            decision=decision,
            overall_score=overall,
            dimensions=dimensions,
            covered_issues=covered,
            missing_issues=missing,
            conflicts=list(unresolved_conflicts),
            warnings=warnings,
            corrective_queries=corrective[:4],
        )

    @staticmethod
    def _relevance_score(results: Sequence[RetrievalResult]) -> float:
        scores = [max(float(r.score), 0.0) for r in results]
        if not scores:
            return 0.0
        top = sorted(scores, reverse=True)[:5]
        # Relative, not calibrated: normalise against the best candidate.
        best = max(top) or 1.0
        normalised = [s / best for s in top]
        return min(1.0, sum(normalised) / len(normalised))

    def _authority_score(self, results: Sequence[RetrievalResult]) -> float:
        if not results:
            return 0.0
        total = 0.0
        for result in results:
            meta = result.metadata
            authority = str(meta.get("source_authority", "")).lower()
            kind = str(meta.get("type", "")).upper()
            if authority == "official" or kind in OFFICIAL_TYPES:
                total += 1.0
            elif authority in {"precedent", "court"}:
                total += 0.9
            elif authority == "secondary":
                total += 0.35
            else:
                total += 0.45
        return total / len(results)

    @staticmethod
    def _citation_score(results: Sequence[RetrievalResult]) -> float:
        if not results:
            return 0.0
        total = 0.0
        for result in results:
            meta = result.metadata
            fields = [meta.get("title"), meta.get("type"), meta.get("year"), meta.get("article")]
            total += sum(1 for f in fields if f not in (None, "", "-")) / len(fields)
        return total / len(results)

    @staticmethod
    def _temporal_score(temporal: TemporalReport) -> float:
        if temporal.checked == 0:
            return 0.0
        if temporal.status == "unverified":
            return 0.35
        return max(0.0, temporal.currently_in_force / temporal.checked)

    @staticmethod
    def _diversity_score(results: Sequence[RetrievalResult]) -> float:
        channels = {
            channel
            for r in results
            for channel in str(r.source or "unknown").replace("+", ",").split(",")
            if channel
        }
        return min(1.0, len(channels) / 3)

    @staticmethod
    def _relevance_notes(results: Sequence[RetrievalResult]) -> List[str]:
        return [f"top score relatif {max((r.score for r in results), default=0):.3f}"]

    def _authority_notes(self, results: Sequence[RetrievalResult]) -> List[str]:
        official = sum(
            1
            for r in results
            if str(r.metadata.get("source_authority", "")).lower() == "official"
            or str(r.metadata.get("type", "")).upper() in OFFICIAL_TYPES
        )
        return [f"{official}/{len(results)} sumber resmi"]

    @staticmethod
    def _citation_notes(results: Sequence[RetrievalResult]) -> List[str]:
        missing = [
            r.doc_id
            for r in results
            if not r.metadata.get("article") or not r.metadata.get("title")
        ]
        return [f"{len(missing)} bukti tanpa sitasi pasal lengkap"] if missing else []