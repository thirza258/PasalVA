"""Threshold calibration helper."""

from __future__ import annotations

from scripts.calibrate_thresholds import best_scores, percentile, report
from services.evaluator_service import EvaluatorService
from tests.fakes import FakeCrossEncoder


class TestPercentile:
    def test_median(self):
        assert percentile([1, 2, 3, 4, 5], 0.5) == 3

    def test_bounds(self):
        assert percentile([1, 2, 3], 0.0) == 1
        assert percentile([1, 2, 3], 1.0) == 3

    def test_unsorted_input(self):
        assert percentile([5, 1, 3], 0.5) == 3

    def test_empty(self):
        assert percentile([], 0.5) == 0.0

    def test_single_value(self):
        assert percentile([7], 0.9) == 7


class TestBestScores:
    def test_reports_the_top_score_per_query(self, seeded_pipeline):
        evaluator = EvaluatorService(
            model=FakeCrossEncoder(scores={"anything": 0.0})
        )
        scores = best_scores(["konsumen keamanan", "komputer"], seeded_pipeline, evaluator)

        assert len(scores) == 2
        assert all(0.0 <= s <= 1.0 for s in scores)

    def test_a_query_with_no_candidates_scores_zero(self, hybrid_pipeline, evaluator):
        assert best_scores(["apa saja"], hybrid_pipeline, evaluator) == [0.0]


class TestReport:
    def test_separable_distributions_produce_a_recommendation(self, capsys):
        report(relevant=[0.9, 0.85, 0.8, 0.75], irrelevant=[0.1, 0.05, 0.02])
        out = capsys.readouterr().out

        assert "upper_threshold=" in out
        assert "lower_threshold=" in out

    def test_overlapping_distributions_are_called_out(self, capsys):
        """If the reranker cannot separate on-topic from off-topic, saying so
        beats emitting a threshold that means nothing."""
        report(relevant=[0.5, 0.4], irrelevant=[0.6, 0.55])
        assert "overlap" in capsys.readouterr().out.lower()

    def test_relevant_only_still_gives_a_starting_point(self, capsys):
        report(relevant=[0.9, 0.7, 0.5], irrelevant=[])
        out = capsys.readouterr().out

        assert "upper_threshold=" in out
        assert "off-topic" in out or "Re-run" in out

    def test_no_data_is_handled(self, capsys):
        report(relevant=[], irrelevant=[])
        assert "Nothing to recommend" in capsys.readouterr().out
