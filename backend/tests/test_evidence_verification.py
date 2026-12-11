"""Unit tests for Indonesian Legal Evidence Verification Engine."""

from services.evidence_verification import LegalEvidenceVerifier
from services.rag_service import RetrievalResult


class TestLegalEvidenceVerifier:
    def test_insufficient_evidence_when_empty(self):
        verifier = LegalEvidenceVerifier()
        report = verifier.verify_evidence("Apakah sah PHK mutasi?", [])
        assert report.evidence_status == "insufficient"
        assert report.coverage == 0.0
        assert report.requires_human_review is True

    def test_detects_revoked_kuhp_lama_conflict(self):
        verifier = LegalEvidenceVerifier()
        fake_result = RetrievalResult(
            document="Pasal 310 KUHP lama (WvS/1946) pencemaran nama baik diancam 9 bulan.",
            metadata={
                "doc_id": "KUHP_LAMA",
                "title": "Kitab Undang-Undang Hukum Pidana (WvS/1946)",
                "status": "dicabut",
                "source_authority": "official",
            },
            score=0.9,
        )
        report = verifier.verify_evidence(
            query="Apakah pasal 310 KUHP pencemaran nama baik berlaku?",
            evidence=[fake_result],
            legal_issues=["unsur_pencemaran_nama_baik"],
            as_of_date="2026-11-14",
        )
        assert report.temporal_validity == "outdated_warning"
        assert len(report.source_conflicts) > 0
        assert any(c["type"] == "LEX_POSTERIOR" for c in report.source_conflicts)
        # The transition is disclosed with a known resolution, so it must not
        # be treated as an unresolved conflict that forces abstention.
        assert all(c.get("resolved") for c in report.source_conflicts)
        assert report.evidence_status != "conflicting"

    def test_sufficient_evidence_for_active_law(self):
        verifier = LegalEvidenceVerifier()
        fake_result = RetrievalResult(
            document="Pasal 36 huruf k PP 35/2021 mengatur alasan PHK karena pelanggaran ketentuan kerja setelah surat peringatan.",
            metadata={
                "doc_id": "PP_35_2021:Pasal_36",
                "title": "PP No. 35 Tahun 2021",
                "status": "berlaku",
                "source_authority": "official",
            },
            score=0.95,
        )
        report = verifier.verify_evidence(
            query="Apa alasan PHK pekerja?",
            evidence=[fake_result],
            legal_issues=["pelanggaran_ketentuan_kerja"],
            as_of_date="2026-11-14",
        )
        assert report.temporal_validity == "verified"
        assert report.coverage >= 0.7
        assert report.evidence_status == "sufficient"
