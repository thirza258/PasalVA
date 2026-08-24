"""Build a corpus file from the pasal.id API.

The repository shipped no data path that worked: ``seed/data/regulation.csv`` was
gitignored and absent, so a fresh clone had nothing to ingest. This script
produces that file from the API the project already integrates with.

    export PASAL_API_KEY=pasal_...
    python backend/seed/fetch_corpus.py --topics topics.txt --out corpus.jsonl
    python backend/seed/inject_data.py --source corpus.jsonl

Full article text (rather than search snippets) needs ``--full``, which follows
each hit to ``/laws/{frbr_uri}``. That is a lot more requests, so both endpoints
are rate-limited here to the documented allowances:

    /search                60/min,  360/hour
    /laws/{frbr_uri}       60/min,  360/hour

There is no bulk export from pasal.id. For a whole-corpus mirror, see
``seed/data/README.md``.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, Iterable, List, Optional, Set

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.pasal_service import PasalAPIError, PasalService  # noqa: E402

logger = logging.getLogger("fetch-corpus")

# Broad starting points across the areas a general legal assistant is asked
# about. Override with --topics.
DEFAULT_TOPICS = [
    "hak konsumen", "perlindungan konsumen", "ganti rugi konsumen",
    "hak pekerja", "upah minimum", "pemutusan hubungan kerja", "cuti tahunan",
    "jam kerja", "pesangon",
    "perlindungan data pribadi", "kebocoran data", "persetujuan data pribadi",
    "informasi dan transaksi elektronik", "pencemaran nama baik",
    "akses ilegal komputer",
    "perjanjian", "wanprestasi", "perbuatan melawan hukum", "syarat sah perjanjian",
    "pencurian", "penipuan", "penggelapan", "korupsi",
    "hak asasi manusia", "kebebasan berpendapat", "kesamaan di hadapan hukum",
    "perkawinan", "waris", "hak cipta", "merek", "paten",
    "pajak penghasilan", "pajak pertambahan nilai",
    "perizinan berusaha", "lingkungan hidup", "kesehatan", "pendidikan",
]


class RateLimiter:
    """Sliding-window limiter for the documented per-minute/per-hour caps."""

    def __init__(self, per_minute: int, per_hour: int):
        self.per_minute = per_minute
        self.per_hour = per_hour
        self._calls: Deque[float] = deque()

    def acquire(self) -> None:
        while True:
            now = time.monotonic()
            while self._calls and now - self._calls[0] > 3600:
                self._calls.popleft()

            last_minute = sum(1 for t in self._calls if now - t <= 60)
            wait = 0.0
            if last_minute >= self.per_minute:
                wait = 60 - (now - next(t for t in self._calls if now - t <= 60))
            elif len(self._calls) >= self.per_hour:
                wait = 3600 - (now - self._calls[0])

            if wait <= 0:
                self._calls.append(now)
                return

            logger.info("rate limit reached, sleeping %.0fs", wait)
            time.sleep(min(wait + 0.1, 60))


def _record(snippet: str, metadata: Dict[str, Any]) -> Dict[str, Any]:
    keep = ("title", "type", "number", "year", "status", "article", "frbr_uri", "source_url")
    record = {"text": snippet}
    record.update({k: metadata[k] for k in keep if metadata.get(k) is not None})
    return record


def _articles_from_detail(detail: Dict[str, Any], work: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Flatten a /laws/{frbr_uri} payload into one record per article."""
    records: List[Dict[str, Any]] = []
    for article in detail.get("articles") or []:
        if not isinstance(article, dict):
            continue
        content = (article.get("content") or "").strip()
        if not content:
            continue
        number = article.get("number")
        kind = (article.get("type") or "").lower()
        label = f"Pasal {number}" if kind == "pasal" and number else (
            f"{article.get('type', '')} {number}".strip() or None
        )
        records.append(
            _record(
                content,
                {
                    "title": work.get("title"),
                    "type": work.get("type"),
                    "number": work.get("number"),
                    "year": work.get("year"),
                    "status": work.get("status"),
                    "article": label,
                    "frbr_uri": work.get("frbr_uri"),
                },
            )
        )
    return records


def fetch(
    topics: Iterable[str],
    out_path: Path,
    limit_per_topic: int = 20,
    full: bool = False,
    service: Optional[PasalService] = None,
) -> int:
    service = service or PasalService()
    if not service.is_configured():
        raise SystemExit(
            "PASAL_API_KEY is not set. Register at https://pasal.id/akun, "
            "generate a personal access token, then export PASAL_API_KEY."
        )

    search_limiter = RateLimiter(per_minute=60, per_hour=360)
    detail_limiter = RateLimiter(per_minute=60, per_hour=360)

    seen_text: Set[str] = set()
    seen_works: Set[str] = set()
    records: List[Dict[str, Any]] = []

    for topic in topics:
        search_limiter.acquire()
        try:
            response = service.search_pasal(topic, limit=limit_per_topic)
        except PasalAPIError as exc:
            logger.warning("search '%s' failed: %s", topic, exc)
            continue

        snippets, metadatas = service._get_snippets_and_metadata(response)
        added = 0

        for snippet, metadata in zip(snippets, metadatas):
            if snippet in seen_text:
                continue
            seen_text.add(snippet)
            records.append(_record(snippet, metadata))
            added += 1

        if full:
            for uri in service.get_frbr_uri(response):
                if uri in seen_works:
                    continue
                seen_works.add(uri)
                detail_limiter.acquire()
                try:
                    detail = service.search_hukum_detail(uri)
                except PasalAPIError as exc:
                    logger.warning("detail '%s' failed: %s", uri, exc)
                    continue

                work = detail.get("work") or {"frbr_uri": uri}
                for record in _articles_from_detail(detail, work):
                    if record["text"] in seen_text:
                        continue
                    seen_text.add(record["text"])
                    records.append(record)
                    added += 1

        logger.info("'%s' -> +%d records (total %d)", topic, added, len(records))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    logger.info("wrote %d records to %s", len(records), out_path)
    return len(records)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch a legal corpus from pasal.id.")
    parser.add_argument("--topics", type=Path, help="file with one search topic per line")
    parser.add_argument(
        "--out", type=Path, default=Path("backend/seed/data/corpus.jsonl"),
        help="output JSONL path",
    )
    parser.add_argument(
        "--limit", type=int, default=20, help="results per topic (API caps this at 20)"
    )
    parser.add_argument(
        "--full", action="store_true",
        help="follow each hit to /laws/{frbr_uri} for complete article text (slower)",
    )
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    topics = (
        [t.strip() for t in args.topics.read_text(encoding="utf-8").splitlines() if t.strip()]
        if args.topics
        else DEFAULT_TOPICS
    )

    fetch(topics, args.out, limit_per_topic=args.limit, full=args.full)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
