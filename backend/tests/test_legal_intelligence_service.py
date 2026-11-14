"""Unit tests for Legal Intelligence Service and ILR-Bench Evaluator."""

from services.benchmark_service import BenchmarkEvaluator
from services.legal_intelligence_service import LegalIntelligenceService


class TestLegalIntelligenceService:
    def test_end_to_end_analysis(self):
        service = LegalIntelligenceService()
        result = service.analyze_legal_question(
            "Apakah perusahaan boleh melakukan PHK terhadap karyawan yang menolak mutasi ke luar kota?"
        )

        assert "answer" in result
        assert len(result["answer"]) > 50
        assert "traces" in result
        assert len(result["traces"]) == 5  # 5 stages traced
        assert "verification" in result
        assert "structured_output" in result
        assert len(result["sources"]) > 0

    def test_query_understanding_stage(self):
        service = LegalIntelligenceService()
        analysis = service.query_analyzer.analyze("Bagaimana aturan pesangon PHK karyawan?")
        assert analysis.jurisdiction == "Indonesia"
        assert "employment_law" in analysis.domain
        assert len(analysis.legal_issues) > 0

    def test_research_planner_stage(self):
        service = LegalIntelligenceService()
        analysis = service.query_analyzer.analyze("Penolakan mutasi dan PHK")
        plan = service.planner.plan("Penolakan mutasi dan PHK", analysis)
        assert len(plan.tasks) >= 2
        assert all(t.subquery for t in plan.tasks)


class TestBenchmarkEvaluator:
    def test_load_and_run_benchmark(self):
        evaluator = BenchmarkEvaluator()
        benchmark_data = evaluator.load_benchmark()
        assert len(benchmark_data.get("samples", [])) >= 5

        # Run on a subset of 3 samples for fast unit testing
        run_res = evaluator.run_benchmark(max_samples=3)
        assert run_res["total_samples"] == 3
        metrics = run_res["metrics"]
        assert "recall_at_k" in metrics
        assert "mrr" in metrics
        assert "temporal_validity_accuracy" in metrics
        assert metrics["recall_at_k"] >= 0.0
