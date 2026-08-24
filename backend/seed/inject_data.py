"""Ingest a legal corpus into ChromaDB.

Run from the repository root (or anywhere — paths are resolved relative to this
file)::

    python backend/seed/inject_data.py                    # bundled sample corpus
    python backend/seed/inject_data.py --source my.csv    # your own CSV/JSONL
    python backend/seed/inject_data.py --reset            # rebuild from scratch
    python backend/seed/inject_data.py --dry-run          # chunk without writing

What changed from the original script:

* It hardcoded ``model="embeddinggemma"`` while the query path read a different
  model from settings. The two produced different-sized vectors against the same
  collection, so nothing seeded here was ever retrievable. Both now read
  ``DENSE_EMBEDDING_MODEL``.
* Ids were ``str(i)`` over the enumeration index, so re-running with a changed
  corpus silently overwrote unrelated rows. Ids are content hashes now, which
  makes re-ingestion idempotent.
* No metadata was attached at all, so retrieved passages could not be cited —
  and the hybrid pipeline's ``meta['document']`` lookup raised ``KeyError`` on
  every one of them.
* A failed batch aborted the run with a traceback and no way to resume.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from core.config import get_settings  # noqa: E402
from services.chroma_service import ChromaService, content_hash  # noqa: E402
from services.embedding_service import EmbeddingService  # noqa: E402

logger = logging.getLogger("seed")

DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_SOURCE = DATA_DIR / "sample_regulations.csv"

# Columns the loader understands. "text" is required; the rest become metadata
# and are what makes a retrieved passage citable.
TEXT_COLUMNS = ("text", "content", "concatenated", "isi", "body")
METADATA_COLUMNS = (
    "title", "type", "number", "year", "status", "article", "frbr_uri", "source_url",
)


def load_records(path: Path) -> List[Dict[str, Any]]:
    """Read a CSV or JSONL corpus into ``{"text": ..., **metadata}`` records."""
    if not path.exists():
        raise FileNotFoundError(
            f"corpus not found: {path}\n"
            f"Either pass --source, or use the bundled sample at {DEFAULT_SOURCE}."
        )

    if path.suffix.lower() in {".jsonl", ".ndjson"}:
        rows: Iterable[Dict[str, Any]] = (
            json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
        )
    elif path.suffix.lower() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        rows = payload if isinstance(payload, list) else payload.get("results", [])
    else:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))

    records: List[Dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        text = next(
            (str(row[c]).strip() for c in TEXT_COLUMNS if row.get(c) and str(row[c]).strip()),
            "",
        )
        if not text:
            continue
        record: Dict[str, Any] = {"text": text}
        for column in METADATA_COLUMNS:
            value = row.get(column)
            if value not in (None, ""):
                record[column] = value
        records.append(record)

    if not records:
        raise ValueError(
            f"{path} produced no usable rows. Expected a text column named one of "
            f"{TEXT_COLUMNS}."
        )
    return records


def chunk_records(
    records: List[Dict[str, Any]], chunk_size: int, chunk_overlap: int
) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Split each record's text, copying its metadata onto every chunk."""
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        # Prefer paragraph, then sentence, then clause boundaries so a chunk
        # rarely ends mid-provision.
        separators=["\n\n", "\n", ". ", "; ", ", ", " ", ""],
    )

    documents: List[str] = []
    metadatas: List[Dict[str, Any]] = []
    seen: set[str] = set()

    for record in records:
        text = " ".join(record["text"].split())
        metadata = {k: v for k, v in record.items() if k != "text"}

        chunks = splitter.split_text(text) or [text]
        for position, chunk in enumerate(chunks):
            chunk = chunk.strip()
            if len(chunk) < 40:
                continue  # a 3-word fragment is noise in a retrieval corpus
            digest = content_hash(chunk)
            if digest in seen:
                continue
            seen.add(digest)

            documents.append(chunk)
            metadatas.append(
                {
                    **metadata,
                    "chunk_index": position,
                    "chunk_count": len(chunks),
                    "retrieval_source": "seed",
                }
            )

    return documents, metadatas


def ingest(
    source: Path,
    reset: bool = False,
    dry_run: bool = False,
    batch_size: int = 64,
) -> int:
    settings = get_settings()

    records = load_records(source)
    documents, metadatas = chunk_records(
        records, settings.CHUNK_SIZE, settings.CHUNK_OVERLAP
    )
    logger.info(
        "%d records -> %d chunks (size=%d overlap=%d)",
        len(records),
        len(documents),
        settings.CHUNK_SIZE,
        settings.CHUNK_OVERLAP,
    )

    if dry_run:
        for doc, meta in list(zip(documents, metadatas))[:3]:
            logger.info("sample chunk %s: %s", meta.get("title", "?"), doc[:120])
        return len(documents)

    chroma = ChromaService(collection_name=settings.DENSE_RAG_COLLECTION)
    embeddings = EmbeddingService()

    if reset:
        logger.warning("resetting collection '%s'", settings.DENSE_RAG_COLLECTION)
        chroma.client.delete_collection(settings.DENSE_RAG_COLLECTION)
        chroma = ChromaService(collection_name=settings.DENSE_RAG_COLLECTION)

    written = 0
    for start in range(0, len(documents), batch_size):
        batch_docs = documents[start : start + batch_size]
        batch_meta = metadatas[start : start + batch_size]
        try:
            vectors = embeddings.embed_documents(batch_docs)
            written += chroma.insert_to_chroma(
                documents=batch_docs,
                metadatas=batch_meta,
                embeddings=vectors,
                ids=[content_hash(d) for d in batch_docs],
            )
        except Exception as exc:
            # Content-hash ids make the run resumable: re-running skips whatever
            # already landed, so one bad batch does not cost the whole ingest.
            logger.error(
                "batch %d failed (%s). Re-run to resume — completed chunks are skipped.",
                start // batch_size + 1,
                exc,
            )
            raise

        logger.info("ingested %d/%d chunks", min(start + batch_size, len(documents)), len(documents))

    total = chroma.get_collection_count()
    logger.info(
        "done: %d new chunks written, collection '%s' now holds %d",
        written,
        settings.DENSE_RAG_COLLECTION,
        total,
    )
    return written


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Seed the PasalVA legal corpus.")
    parser.add_argument(
        "--source", type=Path, default=DEFAULT_SOURCE,
        help=f"CSV/JSON/JSONL corpus to ingest (default: {DEFAULT_SOURCE.name})",
    )
    parser.add_argument("--reset", action="store_true", help="delete the collection first")
    parser.add_argument("--dry-run", action="store_true", help="chunk and report, write nothing")
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    try:
        ingest(args.source, reset=args.reset, dry_run=args.dry_run, batch_size=args.batch_size)
    except FileNotFoundError as exc:
        logger.error("%s", exc)
        return 2
    except Exception as exc:
        logger.error("ingest failed: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
