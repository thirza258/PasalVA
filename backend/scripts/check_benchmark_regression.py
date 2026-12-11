"""Run ILR-Bench and fail the build when critical quality metrics regress.

Usage (from the repository root, with the backend virtualenv active):

    python backend/scripts/check_benchmark_regression.py
    python backend/scripts/check_benchmark_regression.py --max-samples 8 --baseline run_abc

Exit codes:
    0  metrics passed, or no baseline exists yet
    1  a critical metric regressed beyond its threshold
    2  benchmark execution failed
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-samples", type=int, default=None)
    parser.add_argument("--baseline", default=None)
    args = parser.parse_args()

    from services.benchmark_service import BenchmarkEvaluator

    try:
        evaluator = BenchmarkEvaluator()
        run = evaluator.run_benchmark(
            max_samples=args.max_samples,
            baseline_run_id=args.baseline,
        )
    except Exception as exc:
        print(f"Benchmark execution failed: {exc}", file=sys.stderr)
        return 2

    regression = run.get("regression", {})
    print(json.dumps({
        "run_id": run.get("run_id"),
        "dataset_version": run.get("dataset_version"),
        "corpus_version": run.get("corpus_version"),
        "metrics": run.get("metrics"),
        "regression": regression,
    }, ensure_ascii=False, indent=2))

    if regression.get("status") == "regressed":
        print("Critical benchmark regression detected.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())