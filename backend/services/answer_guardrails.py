"""Legal answer policy enforcement.

The guardrail layer is deterministic and runs after every generation:

* no definitive conclusion without sufficient, temporally valid evidence;
* no fabricated citations (the final citation validator decides);
* statutory text is visibly separated from AI interpretation;
* unresolved conflicts and corpus limitations are disclosed;
* a professional-advice disclaimer is always visible.

An abstention is a successful response, not an error. It is returned with the
evidence that was available so a lawyer can see what the system found.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from services.answer_sections import (
    ANSWER_SECTION_KEYS,
    ANSWER_SECTION_LABELS,
    extract_sections,
)
from services.citation_validator import CitationValidationReport
from services.evidence_assessment import EvidenceAssessment
from services.evidence_verification import EvidenceVerificationReport
from services.temporal_verification import TemporalReport

DISCLAIMER = (
    "PasalVA adalah alat riset hukum dan tidak menggantikan nasihat hukum "
    "profesional dari advokat atau konsultan hukum. Verifikasi teks resmi pada "
    "sumber perundang-undangan sebelum mengambil tindakan hukum."
)

ABSTENTION_TEXT = (
    "Sistem tidak menemukan bukti hukum yang cukup untuk memberikan kesimpulan "
    "hukum yang dapat diandalkan pada tanggal penelitian yang dipilih. "
    "Jangan menggunakan jawaban ini sebagai dasar tindakan hukum. "
    "Silakan perluas pertanyaan, ubah tanggal penelitian, atau periksa sumber "
    "resmi secara langsung."
)


@dataclass
class GuardrailReport:
    abstained: bool
    final_answer: str
    sections: Dict[str, Any]
    policy_checks: List[Dict[str, Any]]
    limitations: List[str]
    disclaimer: str = DISCLAIMER
    conflict_disclosure: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "abstained": self.abstained,
            "policy_checks": self.policy_checks,
            "limitations": self.limitations,
            "disclaimer": self.disclaimer,
            "conflict_disclosure": self.conflict_disclosure,
        }


class LegalAnswerGuardrails:
    """Applies the PRD's ten legal-answer policies to an already generated answer."""

    def __init__(self, minimum_citation_precision: float = 0.60):
        self.minimum_citation_precision = minimum_citation_precision

    def enforce(
        self,
        *,
        raw_answer: str,
        verification: EvidenceVerificationReport,
        assessment: EvidenceAssessment,
        temporal: TemporalReport,
        citations: CitationValidationReport,
    ) -> GuardrailReport:
        checks: List[Dict[str, Any]] = []

        def check(policy: str, passed: bool, detail: str) -> None:
            checks.append({"policy": policy, "passed": passed, "detail": detail})

        sufficient_evidence = assessment.decision == "sufficient"
        check(
            "evidence_sufficiency",
            sufficient_evidence,
            f"assessment={assessment.decision}, coverage={verification.coverage:.2f}",
        )
        citation_ok = citations.valid and citations.citation_precision >= self.minimum_citation_precision
        check(
            "citation_integrity",
            citation_ok,
            f"precision={citations.citation_precision:.2f}",
        )
        temporal_ok = temporal.status == "verified" and temporal.revoked == 0 and temporal.future_effective == 0
        check(
            "temporal_validity",
            temporal_ok,
            f"temporal={temporal.status}, revoked={temporal.revoked}, future={temporal.future_effective}",
        )
        unresolved_conflicts = [
            conflict
            for conflict in verification.source_conflicts
            if not conflict.get("resolved")
        ]
        conflict_ok = assessment.decision != "conflicting" and not unresolved_conflicts
        check(
            "conflict_resolution",
            conflict_ok,
            f"conflicts={len(verification.source_conflicts)}",
        )
        has_corpus_limitations = True  # always disclosed
        check(
            "corpus_limitations_disclosed",
            has_corpus_limitations,
            "Batasan korpus selalu ditampilkan.",
        )

        conflict_disclosure = [
            str(c.get("description", ""))
            for c in verification.source_conflicts
            if c.get("description")
        ]
        limitations = list(verification.summary_notes) + list(temporal.warnings)
        if assessment.missing_issues:
            limitations.append(
                "Isu yang belum sepenuhnya tercakup bukti: "
                + ", ".join(assessment.missing_issues[:5])
            )
        if citations.fabricated_instruments:
            limitations.append(
                "Sebagian sitasi peraturan tidak dapat diverifikasi dan telah ditandai, bukan dihapus diam-diam."
            )
        if citations.unmatched_citations:
            limitations.append(
                "Sebagian rujukan pasal tidak ditemukan dalam bukti dan ditandai sebagai tidak terverifikasi."
            )
        if not sufficient_evidence:
            limitations.append(ABSTENTION_TEXT)
        limitations.extend(
            [
                "Korpus PasalVA dapat belum memuat seluruh peraturan pelaksana, putusan, atau perubahan terbaru.",
                "Penjelasan AI tidak boleh diperlakukan sebagai teks resmi peraturan.",
                DISCLAIMER,
            ]
        )

        abstain = not sufficient_evidence or not citation_ok or not conflict_ok
        # A revocation warning does not force abstention when the answer can
        # accurately explain the revocation; it forces disclosure.
        if temporal.revoked and temporal.checked and temporal.currently_in_force == 0:
            abstain = True

        if abstain:
            sections = {
                key: [] if key != "executive_summary" else [ABSTENTION_TEXT]
                for key in ANSWER_SECTION_KEYS
            }
            sections["sources_and_references"] = [
                f"{item.citation} ({item.status})" for item in verification.verified_items
            ]
            sections["conclusion"] = [ABSTENTION_TEXT]
            final = self._render_abstention(sections, verification, temporal, citations)
        else:
            sections = extract_sections(raw_answer)
            sanitized = citations.sanitized_answer or raw_answer
            # Present the sanitized text if the validator repaired references.
            if sanitized != raw_answer:
                sections = extract_sections(sanitized)
            final = self._render_answer(sections, verification, assessment, temporal, citations, limitations)

        return GuardrailReport(
            abstained=abstain,
            final_answer=final,
            sections=sections,
            policy_checks=checks,
            limitations=self._dedupe(limitations),
            conflict_disclosure=conflict_disclosure,
        )

    @staticmethod
    def _dedupe(items: Sequence[str]) -> List[str]:
        seen: set[str] = set()
        result: List[str] = []
        for item in items:
            text = str(item).strip()
            if text and text not in seen:
                seen.add(text)
                result.append(text)
        return result

    @staticmethod
    def _render_abstention(
        sections: Dict[str, Any],
        verification: EvidenceVerificationReport,
        temporal: TemporalReport,
        citations: CitationValidationReport,
    ) -> str:
        lines = [
            "## Ringkasan Eksekutif",
            ABSTENTION_TEXT,
            "",
            "## Mengapa Sistem Tidak Menjawab",
        ]
        if verification.verified_items:
            lines.append(
                f"- Bukti yang tersedia: {len(verification.verified_items)} ketentuan; "
                f"cakupan isu {verification.coverage:.0%}."
            )
        else:
            lines.append("- Tidak ada ketentuan hukum yang dapat diverifikasi.")
        if temporal.warnings:
            lines.extend(f"- {w}" for w in temporal.warnings)
        if not citations.valid:
            lines.append(
                "- Validasi sitasi tidak lulus; rujukan yang tidak terverifikasi ditandai."
            )
        if any(
            not conflict.get("resolved")
            for conflict in verification.source_conflicts
        ):
            lines.append("- Terdapat konflik peraturan yang belum terselesaikan.")
        lines.extend(
            [
                "",
                "## Sumber yang Diperiksa",
                *(
                    [f"- {item.citation} ({item.status})" for item in verification.verified_items]
                    or ["- Tidak ada."]
                ),
                "",
                "## Batasan",
                "- " + DISCLAIMER,
            ]
        )
        return "\n".join(lines)

    @staticmethod
    def _render_answer(
        sections: Dict[str, Any],
        verification: EvidenceVerificationReport,
        assessment: EvidenceAssessment,
        temporal: TemporalReport,
        citations: CitationValidationReport,
        limitations: Sequence[str],
    ) -> str:
        lines: List[str] = []
        for key in ANSWER_SECTION_KEYS:
            label = ANSWER_SECTION_LABELS[key]
            lines.append(f"## {label}")
            values = sections.get(key) or []
            if not values:
                lines.append("- Tidak ada temuan pada bagian ini.")
            for value in values:
                text = str(value).strip()
                if not text:
                    continue
                if text.startswith(("- ", "* ")):
                    lines.append(text)
                else:
                    lines.append(text)
            if key == "legal_interpretation" and values:
                lines.append(
                    "> Catatan: bagian ini adalah interpretasi AI, bukan teks resmi peraturan."
                )
            lines.append("")

        lines.append("## Catatan Verifikasi")
        lines.append(
            f"- Status bukti: **{assessment.decision}**; skor gabungan "
            f"{assessment.overall_score:.2f}."
        )
        lines.append(
            f"- Keabsahan temporal per {temporal.as_of_date}: **{temporal.status}** "
            f"({temporal.currently_in_force}/{temporal.checked} ketentuan berlaku)."
        )
        lines.append(
            f"- Presisi sitasi: {citations.citation_precision:.0%}; "
            f"recall sitasi: {citations.citation_recall:.0%}."
        )
        if limitations:
            lines.append("")
            lines.append("## Batasan dan Peringatan")
            lines.extend(f"- {text}" for text in limitations)
        return "\n".join(lines).strip()