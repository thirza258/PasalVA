"""Pick CRAG thresholds from your own corpus instead of guessing.

``upper_threshold`` and ``lower_threshold`` decide whether an answer is written
from the local corpus, refined first, or thrown away in favour of a live API
lookup. They shipped as ``0.0``, which made every document "correct" and turned
Corrective RAG into a no-op. The defaults now in ``config.py`` (0.55 / 0.20) are
reasonable starting points, **not** calibrated values — a cross-encoder's score
distribution shifts with the corpus, the language, and the checkpoint.

This script scores real queries against your real corpus and reports where the
bands should sit.

    # Two files, one query per line.
    python backend/scripts/calibrate_thresholds.py \
        --relevant questions_we_can_answer.txt \
        --irrelevant questions_we_cannot.txt

`--relevant` holds questions the corpus genuinely covers; `--irrelevant` holds
off-topic ones (ask about a legal area you did not ingest). The gap between the
two score distributions is what the thresholds are separating.

With only `--relevant`, it reports percentiles so you can eyeball the spread.
"""

from __future__ import annotations

import argparse
import logging
import statistics
import sys
from pathlib import Path
from typing import List, Optional, Sequence

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from core.config import get_settings  # noqa: E402
from services.evaluator_service import EvaluatorService  # noqa: E402
from services.pipeline_service import HybridRAGPipeline  # noqa: E402

logger = logging.getLogger("calibrate")


def best_scores(
    queries: Sequence[str],
    retrieval: HybridRAGPipeline,
    evaluator: EvaluatorService,
) -> List[float]:
    """Top reranker score for each query — what `evaluate()` actually gates on."""
    scores: List[float] = []
    for query in queries:
        results = retrieval.retrieve(query, rerank=False)
        if not results:
            logger.warning("no candidates retrieved for %r", query)
            scores.append(0.0)
            continue
        top = max(evaluator.score_docs(query, [r.document for r in results]))
        scores.append(top)
        logger.info("%.4f  %s", top, query[:70])
    return scores


def percentile(values: Sequence[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(round(q * (len(ordered) - 1)))))
    return ordered[index]


def report(relevant: List[float], irrelevant: List[float]) -> None:
    print("\n" + "=" * 68)
    print("Score distributions (top reranked score per query)")
    print("=" * 68)

    for label, values in (("relevant", relevant), ("irrelevant", irrelevant)):
        if not values:
            continue
        print(
            f"\n{label:<12} n={len(values):<4} "
            f"min={min(values):.4f}  p10={percentile(values, 0.10):.4f}  "
            f"median={statistics.median(values):.4f}  "
            f"p90={percentile(values, 0.90):.4f}  max={max(values):.4f}"
        )

    if not relevant:
        print("\nNothing to recommend without --relevant queries.")
        return

    if not irrelevant:
        print(
            "\nWithout --irrelevant queries there is no separation to measure.\n"
            "As a rough starting point:\n"
            f"  upper_threshold={percentile(relevant, 0.25):.2f}\n"
            f"  lower_threshold={percentile(relevant, 0.05):.2f}\n"
            "Re-run with off-topic questions for a defensible number."
        )
        return

    # Upper band: most relevant queries should clear it.
    # Lower band: sit above the irrelevant mass so junk is actually rejected.
    upper = percentile(relevant, 0.20)
    lower = max(percentile(irrelevant, 0.90), percentile(relevant, 0.02))

    if lower >= upper:
        print(
            "\n⚠ The two distributions overlap: no threshold separates them.\n"
            "  The reranker is not discriminating on this corpus. Check that\n"
            f"  RERANKER_MODEL ({get_settings().RERANKER_MODEL}) is multilingual,\n"
            "  and that your corpus actually covers the 'relevant' questions."
        )
        lower = upper * 0.4

    overlap = sum(1 for s in irrelevant if s >= upper)
    missed = sum(1 for s in relevant if s < lower)

    print("\n" + "-" * 68)
    print("Recommended settings for .env:")
    print("-" * 68)
    print(f"  upper_threshold={upper:.2f}")
    print(f"  lower_threshold={lower:.2f}")
    print(f"  strip_threshold={lower * 1.25:.2f}")
    print(
        f"\nAt these values: {overlap}/{len(irrelevant)} off-topic queries would be "
        f"wrongly accepted, {missed}/{len(relevant)} on-topic queries wrongly rejected."
    )


def read_queries(path: Optional[Path]) -> List[str]:
    if path is None:
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Calibrate CRAG thresholds.")
    parser.add_argument("--relevant", type=Path, help="queries the corpus should answer")
    parser.add_argument("--irrelevant", type=Path, help="queries the corpus should NOT answer")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(message)s",
    )

    relevant_queries = read_queries(args.relevant)
    irrelevant_queries = read_queries(args.irrelevant)

    if not relevant_queries and not irrelevant_queries:
        parser.error("pass --relevant and/or --irrelevant")

    retrieval = HybridRAGPipeline()
    evaluator = EvaluatorService()

    if retrieval.document_count() == 0:
        print("The vector store is empty. Seed it first:")
        print("  python backend/seed/inject_data.py")
        return 1

    report(
        best_scores(relevant_queries, retrieval, evaluator),
        best_scores(irrelevant_queries, retrieval, evaluator),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
