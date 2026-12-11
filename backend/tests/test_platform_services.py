"""Tests for the platform reliability, evidence and data-infrastructure layers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.pipeline import (
    StageInput,
    StageName,
    StageOutput,
    StageSpec,
    StageStatus,
    PipelineTrace,
    execute_stage,
)
from services.answer_guardrails import ABSTENTION_TEXT, DISCLAIMER, LegalAnswerGuardrails
from services.answer_sections import ANSWER_SECTION_KEYS, extract_sections
from services.citation_validator import FinalCitationValidator
from services.evidence_assessment import LegalEvidenceAssessor
from services.evidence_verification import EvidenceVerificationReport
from services.history_service import HistoryService
from services.ingestion_service import (
    IngestionError,
    IngestionService,
    LegalHierarchyParser,
    normalize_text,
)
from services.legal_graph import LegalKnowledgeGraph
from services.rag_service import RetrievalResult
from services.temporal_verification import (
    TemporalReport,
    TemporalVerificationAgent,
    parse_date,
    state_at_date,
)


def make_result(
    text: str = "Konsumen berhak atas keamanan barang.",
    *,
    doc_id: str = "doc-1",
    title: str = "UU Perlindungan Konsumen",
    type_: str = "UU",
    number: str = "8",
    year: int = 1999,
    article: str = "Pasal 4",
    status: str = "berlaku",
    score: float = 0.9,
    channel: str = "hierarchical",
    **metadata,
) -> RetrievalResult:
    return RetrievalResult(
        document=text,
        metadata={
            "doc_id": doc_id,
            "title": title,
            "type": type_,
            "number": number,
            "year": year,
            "article": article,
            "status": status,
            "source_authority": "official",
            "source_url": "https://peraturan.bpk.go.id/x",
            "data_origin": "verified",
            "provenance": "fixture",
            "retrieval_channel": channel,
            **metadata,
        },
        score=score,
        source=channel,
    )


class TestTemporalVerification:
    def test_future_effective_is_not_in_force(self):
        result = make_result(effective_from="2030-01-01")
        report = TemporalVerificationAgent().verify([result], "2026-06-01")
        assert report.future_effective == 1
        assert report.currently_in_force == 0
        assert report.status == "outdated_warning"

    def test_revoked_before_research_date(self):
        result = make_result(status="dicabut", effective_until="2025-01-01")
        report = TemporalVerificationAgent().verify([result], "2026-06-01")
        assert report.revoked == 1
        assert report.status == "outdated_warning"

    def test_historical_state_before_repeal(self):
        graph = LegalKnowledgeGraph()
        result = make_result(
            text="Pasal 310 KUHP lama.",
            doc_id="KUHP_LAMA",
            title="KUHP Lama",
            type_="KU",
            number="1",
            year=1946,
            article="Pasal 310",
            status="dicabut",
        )
        report = TemporalVerificationAgent(graph=graph).verify([result], "2025-06-01")
        assert report.currently_in_force == 1
        assert report.revoked == 0

    def test_graph_state_at_date_reconstructs_historical_state(self):
        graph = LegalKnowledgeGraph()
        historical = state_at_date(graph, "KUHP_LAMA", "2025-01-01")
        current = state_at_date(graph, "KUHP_LAMA", "2027-01-01")
        assert historical["status"] == "berlaku_historis"
        assert current["status"] == "superseded"

    def test_parse_date_accepts_indonesian_style(self):
        assert parse_date("02-01-2026").isoformat() == "2026-01-02"
        assert parse_date("not a date") is None


class TestCitationValidator:
    def test_valid_citation_matches_evidence(self):
        evidence = [make_result()]
        report = FinalCitationValidator().validate(
            "Berdasarkan UU No. 8 Tahun 1999 Pasal 4, konsumen berhak atas keamanan.",
            evidence,
        )
        assert report.valid is True
        assert report.citation_precision == 1.0
        assert report.fabricated_instruments == []

    def test_fabricated_instrument_is_flagged_and_sanitized(self):
        evidence = [make_result()]
        report = FinalCitationValidator().validate(
            "Berdasarkan UU No. 99 Tahun 2099 Pasal 4, hal ini sah.",
            evidence,
        )
        assert report.valid is False
        assert report.fabricated_instruments
        assert "tidak terverifikasi" in report.sanitized_answer

    def test_unsupported_quote_is_flagged(self):
        evidence = [make_result()]
        report = FinalCitationValidator().validate(
            'Pasal 4 menyatakan "konsumen selalu menang dalam setiap sengketa tanpa kecuali".',
            evidence,
        )
        assert report.unsupported_quotes
        assert report.valid is False

    def test_revoked_law_presented_as_current_is_flagged(self):
        evidence = [
            make_result(
                text="KUHP lama.",
                title="UU No. 1 Tahun 1946",
                number="1",
                year=1946,
                status="dicabut",
                article="Pasal 310",
            )
        ]
        report = FinalCitationValidator().validate(
            "Menurut UU No. 1 Tahun 1946 Pasal 310, pencemaran diancam pidana.",
            evidence,
            as_of_date="2026-06-01",
        )
        assert report.revoked_presented_as_current

    def test_answer_without_citations_fails(self):
        evidence = [make_result()]
        report = FinalCitationValidator().validate("Konsumen selalu dilindungi.", evidence)
        assert report.valid is False


class TestEvidenceAssessment:
    def _temporal(self, status="verified", in_force=1, checked=1):
        return TemporalReport(
            as_of_date="2026-01-01",
            status=status,
            checked=checked,
            currently_in_force=in_force,
            outdated=0,
            future_effective=0,
            revoked=0,
        )

    def test_sufficient_evidence(self):
        results = [
            make_result(
                "Pemutusan hubungan kerja wajib melalui perundingan bipartit.",
                score=1.0,
            ),
            make_result(
                "Pekerja berhak atas pesangon setelah pemutusan hubungan kerja.",
                doc_id="doc-2",
                score=0.8,
                channel="hybrid",
            ),
        ]
        report = LegalEvidenceAssessor().assess(
            "phk",
            results,
            legal_issues=["pemutusan hubungan kerja", "pesangon"],
            temporal=self._temporal(),
        )
        assert report.decision == "sufficient"
        assert report.overall_score > 0.5
        assert report.calibrated is False

    def test_empty_evidence_is_insufficient(self):
        report = LegalEvidenceAssessor().assess(
            "x",
            [],
            legal_issues=["pemutusan hubungan kerja"],
            temporal=self._temporal("unverified", 0, 0),
        )
        assert report.decision == "insufficient"
        assert report.corrective_queries

    def test_conflicts_force_conflicting(self):
        report = LegalEvidenceAssessor().assess(
            "phk",
            [make_result()],
            legal_issues=["pemutusan hubungan kerja"],
            temporal=self._temporal(),
            conflicts=[{"type": "LEX_POSTERIOR", "description": "conflict"}],
        )
        assert report.decision == "conflicting"


class TestGuardrailsAndSections:
    def _verification(self, status="sufficient"):
        return EvidenceVerificationReport(
            evidence_status=status,
            coverage=1.0 if status == "sufficient" else 0.1,
            temporal_validity="verified",
            summary_notes=[],
            verified_items=[],
        )

    def _temporal(self, status="verified"):
        return TemporalReport(
            as_of_date="2026-01-01",
            status=status,
            checked=1,
            currently_in_force=1 if status == "verified" else 0,
            outdated=0,
            future_effective=0,
            revoked=0,
            warnings=[] if status == "verified" else ["outdated"],
        )

    def test_insufficient_evidence_abstains_with_disclaimer(self):
        from services.citation_validator import CitationValidationReport
        from services.evidence_assessment import EvidenceAssessment

        report = LegalAnswerGuardrails().enforce(
            raw_answer="Kesimpulan definitif.",
            verification=self._verification("insufficient"),
            assessment=EvidenceAssessment(
                decision="insufficient",
                overall_score=0.2,
                dimensions=[],
                covered_issues=[],
                missing_issues=["issue"],
                conflicts=[],
            ),
            temporal=self._temporal("unverified"),
            citations=CitationValidationReport(
                valid=False,
                citation_precision=0.2,
                citation_recall=0.0,
                sanitized_answer="Kesimpulan definitif.",
            ),
        )
        assert report.abstained is True
        assert ABSTENTION_TEXT in report.final_answer
        assert DISCLAIMER in report.final_answer

    def test_section_extraction_maps_legacy_headings(self):
        markdown = """### 1. Kesimpulan Singkat
Singkat.
### 2. Dasar Hukum
- UU 8/1999.
### 3. Analisis Hukum
Analisis.
### 4. Penerapan terhadap Fakta
Fakta.
### 5. Pengecualian dan Risiko
Risiko.
### 6. Peraturan Terkait dan Putusan Pengadilan
Terkait.
### 7. Sumber dan Kutipan
Sumber.
### 8. Batasan Analisis
Batasan.
"""
        sections = extract_sections(markdown)
        assert sections["executive_summary"]
        assert sections["applicable_regulations"]
        assert sections["legal_interpretation"]
        assert sections["legal_risks"]
        assert sections["regulatory_relationships"]
        assert sections["sources_and_references"]


class TestPipelineContracts:
    def _input(self):
        return StageInput(
            stage=StageName.QUERY_UNDERSTANDING,
            execution_id="exec-test",
            query="Apakah PHK sah?",
            as_of_date="2026-01-01",
        )

    def test_stage_success_records_timeline(self):
        trace = PipelineTrace("exec-test")
        output = execute_stage(
            StageSpec(
                name=StageName.QUERY_UNDERSTANDING,
                label="Query",
                timeout_s=2,
            ),
            self._input(),
            lambda inp: StageOutput(
                stage=inp.stage,
                status=StageStatus.SUCCEEDED,
                summary="ok",
                data={"analysis": {"domain": ["employment_law"]}},
            ),
            trace=trace,
        )
        assert output.status == StageStatus.SUCCEEDED
        timeline = trace.timeline()
        assert len(timeline) == 10
        assert timeline[0]["status"] == "succeeded"
        assert timeline[1]["status"] == "pending"
        # Data is JSON-safe for persistence.
        json.dumps(trace.summary())

    def test_noncritical_failure_uses_explicit_fallback(self):
        trace = PipelineTrace("exec-test")
        output = execute_stage(
            StageSpec(
                name=StageName.HYBRID_RETRIEVAL,
                label="Hybrid",
                timeout_s=2,
                critical=False,
            ),
            self._input(),
            lambda _inp: (_ for _ in ()).throw(RuntimeError("chroma down")),
            trace=trace,
            fallback=lambda _inp, exc: StageOutput(
                stage=StageName.HYBRID_RETRIEVAL,
                status=StageStatus.SUCCEEDED,
                summary="degraded",
                data={"results": []},
            ),
        )
        assert output.status == StageStatus.DEGRADED
        assert output.fallbacks
        assert trace.fallbacks[0].stage == "hybrid_retrieval"

    def test_critical_failure_raises(self):
        with pytest.raises(RuntimeError):
            execute_stage(
                StageSpec(
                    name=StageName.ANSWER_SYNTHESIS,
                    label="Answer",
                    timeout_s=2,
                    critical=True,
                ),
                StageInput(
                    stage=StageName.ANSWER_SYNTHESIS,
                    execution_id="exec-test",
                    query="q",
                    as_of_date="2026-01-01",
                ),
                lambda _inp: (_ for _ in ()).throw(RuntimeError("llm down")),
            )


class TestIngestion:
    def build(self, tmp_path):
        from services.hierarchical_retriever import HierarchicalLegalStore

        store = HierarchicalLegalStore()
        graph = LegalKnowledgeGraph()
        service = IngestionService(
            hierarchical_store=store,
            graph=graph,
            root=tmp_path / "ingestion",
        )
        return service, store, graph

    def test_parser_preserves_hierarchy(self):
        parser = LegalHierarchyParser()
        segments = parser.parse(
            "BAB I KETENTUAN UMUM\nPasal 1\n(1) Ketentuan pertama.\n(2) Ketentuan kedua.\n"
        )
        assert len(segments) >= 2
        assert segments[0]["chapter"].startswith("BAB I")
        assert segments[0]["article"] == "Pasal 1"
        assert segments[0]["paragraph"] == "Ayat (1)"

    def test_ingestion_creates_immutable_version_and_hierarchy(self, tmp_path):
        service, store, graph = self.build(tmp_path)
        result = service.ingest_text(
            title="UU Uji",
            text="BAB I\nPasal 1\n(1) Ketentuan uji.",
            number="1",
            year=2024,
            effective_date="2024-01-01",
            source_url="https://peraturan.go.id/uu-1-2024",
        )
        assert result["status"] == "succeeded"
        versions = service._versions(result["document_id"])
        assert len(versions) == 1
        assert any("Ketentuan uji" in node.text for node in store.nodes.values())
        assert result["document_id"].upper() in graph.nodes

    def test_duplicate_checksum_does_not_create_new_version(self, tmp_path):
        service, _, _ = self.build(tmp_path)
        kwargs = dict(title="UU Uji", text="Pasal 1\n(1) Sama.", number="2", year=2024)
        first = service.ingest_text(**kwargs)
        second = service.ingest_text(**kwargs)
        assert first["status"] == "succeeded"
        assert second["status"] == "duplicate"
        assert len(service._versions(first["document_id"])) == 1

    def test_new_version_supersedes_old_without_deleting_it(self, tmp_path):
        service, store, _ = self.build(tmp_path)
        first = service.ingest_text(
            title="UU Versi", text="Pasal 1\n(1) Versi pertama.", number="7", year=2024
        )
        second = service.ingest_text(
            title="UU Versi", text="Pasal 1\n(1) Versi kedua.", number="7", year=2024
        )
        assert first["document_id"] == second["document_id"]
        versions = service._versions(first["document_id"])
        assert len(versions) == 2
        current = [n for n in store.snapshot_nodes() if n.metadata.get("is_current") is not False]
        historical = [n for n in store.snapshot_nodes() if n.metadata.get("is_current") is False]
        assert any("kedua" in n.text for n in current)
        assert any("pertama" in n.text for n in historical)
        assert all(n.metadata.get("superseded_by") for n in historical)

    def test_dashboard_counts_jobs_and_sources(self, tmp_path):
        service, _, _ = self.build(tmp_path)
        service.ingest_text(title="UU A", text="Pasal 1\n(1) Isi.", number="1", year=2024)
        dashboard = service.dashboard()
        assert dashboard["documents_processed"] == 1
        assert dashboard["successful_jobs"] == 1
        assert dashboard["sources"] >= 6
        assert dashboard["last_successful_sync"]

    def test_ssrf_allowlist_rejects_unknown_host(self, tmp_path):
        service, _, _ = self.build(tmp_path)
        with pytest.raises(IngestionError):
            service._fetch_remote_text("https://127.0.0.1/internal")

    def test_empty_text_fails_with_clear_error(self, tmp_path):
        service, _, _ = self.build(tmp_path)
        result = service.ingest_text(title="Kosong", text="   ", number="1", year=2024)
        assert result["status"] == "failed"
        assert result["error_category"] == "ingestion_failure"

    def test_normalize_text_removes_nul_and_extra_newlines(self):
        assert "\x00" not in normalize_text("a\x00b")
        assert normalize_text("a\n\n\n\nb") == "a\n\nb"


class TestHistory:
    def test_history_round_trip_and_comparison(self, tmp_path):
        service = HistoryService(path=tmp_path / "history.json")
        base = {
            "query": "Apakah PHK sah?",
            "answer": "Jawaban.",
            "execution_id": "exec-1",
            "research_date": "2026-01-01",
            "research_depth": "standard",
            "corpus_version": "corpus-a",
            "configuration": {"llm_model": "mock"},
            "sources": [{"doc_id": "doc-1", "citation": "UU 1/2024"}],
            "pipeline": {"stages": [{"stage": "query_understanding", "status": "succeeded"}]},
        }
        saved = service.save_execution(base, title="Sesi A")
        assert saved["id"].startswith("research_")
        assert service.get_session(saved["id"])["snapshot"]["answer"] == "Jawaban."

        service.update_session(saved["id"], notes="Catatan", title="Judul baru")
        listed = service.list_sessions(query="catatan")
        assert len(listed) == 1
        assert listed[0]["notes"] == "Catatan"

        project = service.create_project("Proyek")
        service.update_session(saved["id"], project_id=project["id"])
        assert service.list_sessions(project_id=project["id"])

        second = service.save_execution({**base, "corpus_version": "corpus-b"})
        comparison = service.compare(saved["id"], second["id"])
        assert comparison["comparison"]["corpus_version"]["left"] == "corpus-a"
        assert "Sesi" not in service.export_markdown(saved["id"])  # no crash, valid markdown
        assert service.delete_session(second["id"]) is True

    def test_missing_session_returns_none(self, tmp_path):
        service = HistoryService(path=tmp_path / "history.json")
        assert service.get_session("missing") is None
        assert service.export_markdown("missing") is None


class TestApiSurface:
    def test_liveness_and_readiness_are_separate(self, client):
        live = client.get("/health")
        ready = client.get("/ready")
        assert live.status_code == 200
        assert live.json()["status"] == "ok"
        assert ready.status_code in {200, 503}
        assert "components" in ready.json()

    def test_overview_reflects_backend_data(self, client):
        response = client.get("/legal/overview")
        assert response.status_code == 200
        body = response.json()
        assert body["statistics"]["total_provisions"] > 0
        assert "system_health" in body
        assert "data_provenance" in body

    def test_documents_filters_and_detail(self, client):
        response = client.get("/legal/documents", params={"instrument_type": "PP"})
        assert response.status_code == 200
        body = response.json()
        assert all(doc["instrument_type"] == "PP" for doc in body["documents"])
        node = body["documents"][0]
        detail = client.get(f"/legal/documents/{node['id']}")
        assert detail.status_code == 200
        assert detail.json()["node"]["id"] == node["id"]

    def test_graph_path_and_node_detail(self, client):
        path = client.get(
            "/legal/graph/path",
            params={"source": "PP_35_2021", "target": "UU_13_2003"},
        )
        assert path.status_code == 200
        assert path.json()["length"] >= 1
        node = client.get("/legal/graph/nodes/PP_35_2021")
        assert node.status_code == 200
        assert node.json()["neighbors"]

    def test_admin_requires_configuration(self, client):
        response = client.get("/admin/ingestion/dashboard")
        assert response.status_code == 503

    def test_admin_rejects_bad_key(self, client, monkeypatch, tmp_path):
        from core.config import get_settings

        monkeypatch.setenv("ADMIN_API_KEY", "expected")
        get_settings.cache_clear()
        response = client.get(
            "/admin/ingestion/dashboard", headers={"X-Admin-Key": "wrong"}
        )
        assert response.status_code == 401

    def test_admin_key_accepts_correct_key(self, client, monkeypatch):
        from core.config import get_settings

        monkeypatch.setenv("ADMIN_API_KEY", "expected")
        get_settings.cache_clear()
        response = client.get(
            "/admin/ingestion/dashboard", headers={"X-Admin-Key": "expected"}
        )
        assert response.status_code == 200
        assert "documents_processed" in response.json()

    def test_history_endpoints(self, client):
        response = client.get("/history")
        assert response.status_code == 200
        assert "sessions" in response.json()