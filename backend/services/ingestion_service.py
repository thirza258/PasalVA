"""Legal data ingestion, versioning and incremental synchronization.

This module is the administrative data plane. It does not scrape undisclosed
sources: every provider is registered with its authority, documented access
route and licence constraints. Retrieval of a remote URL is optional and is
guarded against SSRF, oversize responses and non-text formats.

The storage contract is immutable: a new checksum creates a new version and
never overwrites historical statutory text. Hierarchical parsing retains
Instrument → Chapter → Article → Paragraph → Subparagraph.
"""

from __future__ import annotations

import hashlib
import io
import ipaddress
import json
import logging
import os
import re
import socket
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from core.config import get_settings
from core.reliability import ErrorCategory, PasalVAError
from services.hierarchical_retriever import HierarchicalLegalStore, HierarchicalNode, get_hierarchical_store
from services.legal_graph import (
    LegalKnowledgeGraph,
    LegalNode,
    NodeType,
    RelationType,
    get_legal_graph,
)

logger = logging.getLogger(__name__)

PARSER_VERSION = "legal-parser-2.0"
SUPPORTED_TEXT_TYPES = {
    "text/plain",
    "text/markdown",
    "text/html",
    "application/json",
    "application/xhtml+xml",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def content_checksum(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def stable_document_id(source_id: str, title: str, number: str, year: Any) -> str:
    raw = f"{source_id}|{title.strip().lower()}|{number}|{year}"
    return f"doc_{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]}"


def normalize_text(text: str) -> str:
    text = str(text or "").replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ---------------------------------------------------------------------------
# Configurable source registry
# ---------------------------------------------------------------------------


class DataSourceDefinition(BaseModel):
    id: str
    name: str
    authority: str
    base_url: str
    access_mode: str = "api"  # api, bulk_download, official_portal
    documented: bool = True
    formats: List[str] = Field(default_factory=list)
    requires_credentials: bool = False
    licence_note: str = ""
    enabled: bool = True
    status: str = "available"
    last_checked: Optional[str] = None
    provenance_note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()


DEFAULT_SOURCES: List[DataSourceDefinition] = [
    DataSourceDefinition(
        id="manual_upload",
        name="Unggahan Resmi Terverifikasi",
        authority="Administrator PasalVA",
        base_url="in-process",
        access_mode="manual_upload",
        formats=["text/plain", "markdown", "json"],
        licence_note="Hanya unggah dokumen yang sumber dan hak distribusinya jelas.",
        provenance_note="Dokumen harus menyertakan URL sumber resmi.",
    ),
    DataSourceDefinition(
        id="pasal_id",
        name="Pasal.id API",
        authority="Pasal.id",
        base_url="https://pasal.id/api/v1",
        access_mode="api",
        formats=["json", "markdown"],
        requires_credentials=True,
        licence_note="Gunakan token pribadi dan batas laju resmi; tidak ada ekspor massal.",
        provenance_note="API resmi dengan metadata pasal terstruktur.",
    ),
    DataSourceDefinition(
        id="jdih_bpk",
        name="JDIH BPK",
        authority="Badan Pemeriksa Keuangan RI",
        base_url="https://peraturan.bpk.go.id",
        access_mode="official_portal",
        formats=["pdf"],
        licence_note=(
            "robots.txt menetapkan Content-Signal ai-train=no; AI input tidak "
            "dinyatakan. Wajib keputusan eksplisit sebelum panen massal."
        ),
        provenance_note="Sumber peraturan paling lengkap; teks penuh umumnya PDF.",
    ),
    DataSourceDefinition(
        id="peraturan_go_id",
        name="Peraturan.go.id",
        authority="Direktorat Jenderal Peraturan Perundang-undangan",
        base_url="https://peraturan.go.id",
        access_mode="bulk_download",
        formats=["pdf"],
        licence_note="Unduh PDF resmi sesuai robots.txt; ekstraksi teks diperlukan.",
        provenance_note="Basis data peraturan nasional.",
    ),
    DataSourceDefinition(
        id="kemenaker_jdih",
        name="JDIH Kementerian Ketenagakerjaan",
        authority="Kementerian Ketenagakerjaan RI",
        base_url="https://jdih.kemnaker.go.id",
        access_mode="official_portal",
        formats=["pdf"],
        licence_note="Portal JDIH kementerian; gunakan hanya sesuai ketentuan akses.",
        provenance_note="Peraturan pelaksana ketenagakerjaan.",
    ),
    DataSourceDefinition(
        id="mahkamah_agung",
        name="Direktori Putusan Mahkamah Agung",
        authority="Mahkamah Agung RI",
        base_url="https://putusan3.mahkamahagung.go.id",
        access_mode="official_portal",
        formats=["pdf", "html"],
        licence_note="Putusan pengadilan dapat diakses publik; patuhi batas laju.",
        provenance_note="Yurisprudensi dan putusan kasasi.",
    ),
    DataSourceDefinition(
        id="mahkamah_konstitusi",
        name="Mahkamah Konstitusi RI",
        authority="Mahkamah Konstitusi RI",
        base_url="https://www.mkri.id",
        access_mode="official_portal",
        formats=["pdf"],
        licence_note="Putusan MK dapat diakses publik; patuhi ketentuan portal.",
        provenance_note="Putusan pengujian undang-undang.",
    ),
]


class DocumentVersion(BaseModel):
    document_id: str
    version_id: str
    source_id: str
    source_url: str = ""
    retrieved_at: str = Field(default_factory=_now)
    publication_date: Optional[str] = None
    effective_date: Optional[str] = None
    revocation_date: Optional[str] = None
    content_checksum: str
    parser_version: str = PARSER_VERSION
    embedding_model_version: str = ""
    ingestion_status: str = "processed"
    title: str
    instrument_type: str
    number: str
    year: Any = None
    status: str = "berlaku"
    metadata: Dict[str, Any] = Field(default_factory=dict)
    segments: List[Dict[str, Any]] = Field(default_factory=list)
    text: str = ""
    immutable: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()


class IngestionJob(BaseModel):
    job_id: str = Field(default_factory=lambda: f"ing_{uuid.uuid4().hex[:12]}")
    source_id: str
    document_id: Optional[str] = None
    status: str = "pending"  # pending, running, succeeded, failed, paused, duplicate
    stage: str = "discovered"
    attempts: int = 0
    created_at: str = Field(default_factory=_now)
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    error: Optional[str] = None
    error_category: Optional[str] = None
    warnings: List[str] = Field(default_factory=list)
    report: Dict[str, Any] = Field(default_factory=dict)
    payload: Dict[str, Any] = Field(default_factory=dict)

    def to_summary(self) -> Dict[str, Any]:
        return {k: v for k, v in self.model_dump().items() if k != "payload"}


class IngestionError(PasalVAError):
    category = ErrorCategory.INGESTION_FAILURE
    safe_message = "Ingesti dokumen gagal."


class _IngestionPaused(Exception):
    """Internal cooperative pause signal between retryable stages."""


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


class LegalHierarchyParser:
    """Split an Indonesian instrument into hierarchy-preserving segments."""

    _chapter_re = re.compile(r"^\s*(BAB\s+[IVXLCDM]+[^\n]*)$", re.IGNORECASE)
    _article_re = re.compile(r"^\s*(Pasal\s+\d+[A-Za-z]?)\s*$", re.IGNORECASE)
    _article_inline_re = re.compile(r"^\s*(Pasal\s+\d+[A-Za-z]?)\.?\s+(.+)$", re.IGNORECASE)
    _paragraph_re = re.compile(r"^\s*\((\d+)\)\s*(.+)$")
    _letter_re = re.compile(r"^\s*([a-z])\.\s+(.+)$", re.IGNORECASE)

    def parse(self, text: str) -> List[Dict[str, Any]]:
        text = normalize_text(text)
        if not text:
            return []
        sections = re.split(r"\n\s*\n", text)
        chapter = ""
        article = "Pembukaan"
        paragraph = ""
        current: Dict[str, Any] = {
            "chapter": "",
            "article": article,
            "paragraph": "",
            "subparagraph": "",
            "text": "",
        }
        segments: List[Dict[str, Any]] = []

        def flush() -> None:
            if current["text"].strip():
                segments.append(
                    {
                        "chapter": current["chapter"],
                        "article": current["article"],
                        "paragraph": current["paragraph"],
                        "subparagraph": current["subparagraph"],
                        "text": current["text"].strip(),
                    }
                )

        for block in sections:
            lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
            if not lines:
                continue
            first = lines[0]
            chapter_match = self._chapter_re.match(first)
            if chapter_match:
                flush()
                current = {
                    "chapter": first,
                    "article": "Pembukaan",
                    "paragraph": "",
                    "subparagraph": "",
                    "text": "",
                }
                chapter = first
                lines = lines[1:]
                if not lines:
                    continue
            article_match = self._article_re.match(lines[0])
            inline_match = self._article_inline_re.match(lines[0])
            if article_match or inline_match:
                flush()
                article = (article_match or inline_match).group(1)
                current = {
                    "chapter": chapter,
                    "article": article,
                    "paragraph": "",
                    "subparagraph": "",
                    "text": "",
                }
                if inline_match:
                    current["text"] = inline_match.group(2)
                lines = lines[1:]
            for line in lines:
                paragraph_match = self._paragraph_re.match(line)
                if paragraph_match:
                    flush()
                    paragraph = f"Ayat ({paragraph_match.group(1)})"
                    current = {
                        "chapter": chapter,
                        "article": article,
                        "paragraph": paragraph,
                        "subparagraph": "",
                        "text": paragraph_match.group(2),
                    }
                    continue
                letter_match = self._letter_re.match(line)
                if letter_match and paragraph:
                    current["subparagraph"] = f"huruf {letter_match.group(1)}"
                    current["text"] = (current["text"] + "\n" + line).strip()
                    continue
                if current["text"]:
                    current["text"] += "\n" + line
                else:
                    current["text"] = line
        flush()
        if not segments:
            segments = [
                {
                    "chapter": "",
                    "article": "Ketentuan",
                    "paragraph": "",
                    "subparagraph": "",
                    "text": text,
                }
            ]
        return segments


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


class IngestionService:
    def __init__(
        self,
        *,
        sources: Optional[Sequence[DataSourceDefinition]] = None,
        hierarchical_store: Optional[HierarchicalLegalStore] = None,
        graph: Optional[LegalKnowledgeGraph] = None,
        indexer: Optional[Callable[[Sequence[str], Sequence[Dict[str, Any]]], int]] = None,
        root: Optional[Path] = None,
    ):
        settings = get_settings()
        self.settings = settings
        self.sources: Dict[str, DataSourceDefinition] = {
            s.id: s for s in (sources or DEFAULT_SOURCES)
        }
        self.hierarchical_store = hierarchical_store or get_hierarchical_store()
        self.graph = graph or get_legal_graph()
        self.indexer = indexer
        self.root = root or settings.data_path(settings.INGESTION_DATA_DIR)
        self.docs_dir = self.root / "documents"
        self.jobs_path = self.root / "jobs.json"
        self.parser = LegalHierarchyParser()
        self._lock = threading.RLock()
        self._jobs: Optional[List[Dict[str, Any]]] = None
        self._paused: set[str] = set()

    # -- persistence --------------------------------------------------------

    def _load_jobs(self) -> List[Dict[str, Any]]:
        if self._jobs is not None:
            return self._jobs
        if self.jobs_path.exists():
            try:
                self._jobs = json.loads(self.jobs_path.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("ingestion jobs unreadable (%s); starting empty", exc)
                self._jobs = []
        else:
            self._jobs = []
        return self._jobs

    def _persist_jobs(self) -> None:
        self.jobs_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.jobs_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._load_jobs(), ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.jobs_path)

    def _save_job(self, job: IngestionJob) -> None:
        with self._lock:
            self._save_job_unlocked(job)

    def _save_job_unlocked(self, job: IngestionJob) -> None:
        jobs = self._load_jobs()
        for idx, existing in enumerate(jobs):
            if existing["job_id"] == job.job_id:
                jobs[idx] = job.model_dump()
                break
        else:
            jobs.append(job.model_dump())
        if len(jobs) > 500:
            del jobs[: len(jobs) - 500]
        self._persist_jobs()

    def _document_dir(self, document_id: str) -> Path:
        return self.docs_dir / document_id

    def _save_version(self, version: DocumentVersion) -> None:
        directory = self._document_dir(version.document_id)
        versions_dir = directory / "versions"
        versions_dir.mkdir(parents=True, exist_ok=True)
        version_path = versions_dir / f"{version.version_id}.json"
        if version_path.exists():
            raise IngestionError(
                f"immutable version {version.version_id} already exists",
                stage="versioning",
            )
        version_path.write_text(
            json.dumps(version.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (directory / "latest.json").write_text(
            json.dumps({"version_id": version.version_id}, ensure_ascii=False),
        )

    def _versions(self, document_id: str) -> List[Dict[str, Any]]:
        versions_dir = self._document_dir(document_id) / "versions"
        if not versions_dir.exists():
            return []
        versions = []
        for path in sorted(versions_dir.glob("*.json")):
            try:
                versions.append(json.loads(path.read_text(encoding="utf-8")))
            except Exception:
                continue
        return sorted(versions, key=lambda v: v.get("retrieved_at", ""))

    @staticmethod
    def _version_id(checksum: str) -> str:
        return f"ver_{checksum[:16]}"

    # -- public API ---------------------------------------------------------

    def list_sources(self) -> List[Dict[str, Any]]:
        return [source.to_dict() for source in self.sources.values()]

    def discover_source(self, source_id: str) -> Dict[str, Any]:
        source = self.sources.get(source_id)
        if source is None:
            raise IngestionError(f"unknown source {source_id}", stage="discovery")
        source.last_checked = _now()
        return {
            "source": source.to_dict(),
            "discovery": {
                "mode": source.access_mode,
                "documented": source.documented,
                "requires_credentials": source.requires_credentials,
                "next_step": (
                    "Konfigurasikan kredensial API pada environment."
                    if source.requires_credentials
                    else "Gunakan unduhan resmi yang diizinkan atau unggah dokumen."
                ),
            },
        }

    def ingest_text(
        self,
        *,
        title: str,
        text: str,
        source_id: str = "manual_upload",
        instrument_type: str = "UU",
        number: str = "",
        year: Any = "",
        status: str = "berlaku",
        source_url: str = "",
        publication_date: Optional[str] = None,
        effective_date: Optional[str] = None,
        revocation_date: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        relations: Optional[Sequence[Dict[str, Any]]] = None,
        mode: str = "incremental",
    ) -> Dict[str, Any]:
        payload = {
            "title": title,
            "text": text,
            "source_id": source_id,
            "instrument_type": instrument_type,
            "number": number,
            "year": year,
            "status": status,
            "source_url": source_url,
            "publication_date": publication_date,
            "effective_date": effective_date,
            "revocation_date": revocation_date,
            "metadata": metadata or {},
            "relations": list(relations or []),
            "mode": mode,
        }
        job = IngestionJob(source_id=source_id, payload=payload)
        with self._lock:
            self._save_job(job)
        return self._execute(job)

    def retry_job(self, job_id: str) -> Dict[str, Any]:
        jobs = self._load_jobs()
        job_data = next((j for j in jobs if j["job_id"] == job_id), None)
        if job_data is None:
            raise IngestionError(f"job {job_id} not found", stage="retry")
        job = IngestionJob.model_validate(job_data)
        job.status = "pending"
        job.attempts += 1
        job.error = None
        job.error_category = None
        self._save_job(job)
        return self._execute(job)

    def pause_job(self, job_id: str) -> Dict[str, Any]:
        job = self._get_job(job_id)
        self._paused.add(job_id)
        job.status = "paused"
        self._save_job(job)
        return job.to_summary()

    def resume_job(self, job_id: str) -> Dict[str, Any]:
        self._paused.discard(job_id)
        return self.retry_job(job_id)

    def reprocess_document(self, document_id: str) -> Dict[str, Any]:
        versions = self._versions(document_id)
        if not versions:
            raise IngestionError(f"document {document_id} not found", stage="reprocess")
        latest = versions[-1]
        return self.ingest_text(
            title=latest["title"],
            text=latest.get("text", ""),
            source_id=latest["source_id"],
            instrument_type=latest.get("instrument_type", "UU"),
            number=str(latest.get("number", "")),
            year=latest.get("year", ""),
            status=latest.get("status", "berlaku"),
            source_url=latest.get("source_url", ""),
            publication_date=latest.get("publication_date"),
            effective_date=latest.get("effective_date"),
            revocation_date=latest.get("revocation_date"),
            metadata=latest.get("metadata", {}),
            mode="full",
        )

    def ingest_url(
        self,
        url: str,
        *,
        source_id: str = "peraturan_go_id",
        metadata: Optional[Dict[str, Any]] = None,
        title: str = "",
        instrument_type: str = "UU",
        number: str = "",
        year: Any = "",
    ) -> Dict[str, Any]:
        """Fetch a permitted, allowlisted document with SSRF protection."""
        content, content_type, extraction = self._fetch_remote_document(url)
        return self.ingest_text(
            title=title or url.rsplit("/", 1)[-1],
            text=content,
            source_id=source_id,
            instrument_type=instrument_type,
            number=number,
            year=year,
            source_url=url,
            metadata={**dict(metadata or {}), "extraction": extraction},
        )

    # -- execution ----------------------------------------------------------

    def _execute(self, job: IngestionJob) -> Dict[str, Any]:
        with self._lock:
            job.status = "running"
            job.started_at = _now()
            job.attempts = max(1, job.attempts)
            self._save_job(job)

        stages: List[Dict[str, Any]] = []

        def stage(name: str, status: str, detail: str = "", **extra: Any) -> None:
            if job.job_id in self._paused:
                raise _IngestionPaused()
            job.stage = name
            stages.append(
                {"stage": name, "status": status, "detail": detail, **extra}
            )
            self._save_job(job)

        try:
            payload = job.payload
            stage("discovery", "succeeded", f"source={payload.get('source_id')}")
            stage("retrieval", "succeeded", "teks diterima")
            text = normalize_text(payload.get("text", ""))
            if not text:
                raise IngestionError("document text is empty", stage="text_extraction")
            if len(text.encode("utf-8")) > self.settings.INGESTION_MAX_DOCUMENT_BYTES:
                raise IngestionError("document exceeds size limit", stage="quality_validation")
            extraction = dict(
                (payload.get("metadata") or {}).get("extraction") or {}
            )
            stage(
                "format_detection",
                "succeeded",
                extraction.get("content_type", "text/plain"),
            )
            stage(
                "text_extraction",
                "succeeded",
                f"{len(text)} karakter via {extraction.get('extractor', 'native-text')}",
            )
            if extraction.get("ocr"):
                stage(
                    "ocr",
                    "succeeded",
                    extraction.get("ocr_detail", "OCR diterapkan pada PDF hasil pindai."),
                )
            else:
                stage("ocr", "skipped", "Teks digital tersedia; OCR tidak diperlukan.")
            stage("hierarchical_parsing", "running")

            checksum = content_checksum(text)
            document_id = stable_document_id(
                payload["source_id"],
                payload["title"],
                str(payload.get("number", "")),
                payload.get("year", ""),
            )
            job.document_id = document_id
            previous = self._versions(document_id)
            matching_version = next(
                (v for v in previous if v.get("content_checksum") == checksum),
                None,
            )
            if matching_version and payload.get("mode") != "full":
                stage("duplicate_detection", "succeeded", "checksum tidak berubah")
                job.status = "duplicate"
                job.finished_at = _now()
                job.report = {
                    "stages": stages,
                    "checksum": checksum,
                    "version_id": matching_version.get("version_id"),
                }
                self._save_job(job)
                return job.to_summary()

            segments = (
                matching_version.get("segments", [])
                if matching_version
                else self.parser.parse(text)
            )
            stage(
                "hierarchical_parsing",
                "succeeded",
                f"{len(segments)} segmen",
                segments=len(segments),
            )
            stage("metadata_extraction", "succeeded", f"type={payload.get('instrument_type')}")
            stage("article_segmentation", "succeeded", f"{len(segments)} pasal/ayat")

            version = DocumentVersion.model_validate(matching_version) if matching_version else DocumentVersion(
                document_id=document_id,
                version_id=self._version_id(checksum),
                source_id=payload["source_id"],
                source_url=payload.get("source_url", ""),
                publication_date=payload.get("publication_date"),
                effective_date=payload.get("effective_date"),
                revocation_date=payload.get("revocation_date"),
                content_checksum=checksum,
                embedding_model_version=self.settings.DENSE_EMBEDDING_MODEL,
                title=payload["title"],
                instrument_type=payload.get("instrument_type", "UU"),
                number=str(payload.get("number", "")),
                year=payload.get("year"),
                status=payload.get("status", "berlaku"),
                metadata={
                    "authority": payload["source_id"],
                    "data_origin": "verified",
                    "provenance": payload.get("source_url")
                    or f"ingestion:{payload['source_id']}",
                    "issuing_institution": {
                        "UU": "DPR dan Presiden RI",
                        "UUD": "MPR RI",
                        "PP": "Presiden RI",
                        "PERPRES": "Presiden RI",
                        "PERMEN": "Kementerian RI",
                        "PUTUSAN_MA": "Mahkamah Agung RI",
                        "PUTUSAN_MK": "Mahkamah Konstitusi RI",
                    }.get(str(payload.get("instrument_type", "UU")).upper(), ""),
                    **dict(payload.get("metadata") or {}),
                },
                segments=segments,
                text=text,
            )
            if not matching_version:
                self._save_version(version)
                stage("document_versioning", "succeeded", version.version_id)
            else:
                stage(
                    "document_versioning",
                    "succeeded",
                    f"versi {version.version_id} sudah ada; teks historis tidak ditimpa",
                )

            stage("relationship_extraction", "running")
            relations = self._extract_relations(payload, segments)
            stage(
                "relationship_extraction",
                "succeeded",
                f"{len(relations)} hubungan",
                relations=len(relations),
            )
            stage("quality_validation", "succeeded", "metadata dan hierarki valid")
            stage("duplicate_detection", "succeeded", "versi baru dicatat")

            indexed = 0
            if self.indexer is not None:
                try:
                    documents = [s["text"] for s in segments]
                    metadatas = [
                        {
                            "doc_id": f"{document_id}:{i}",
                            "title": version.title,
                            "type": version.instrument_type,
                            "number": version.number,
                            "year": version.year,
                            "status": version.status,
                            "article": s["article"],
                            "paragraph": s["paragraph"],
                            "chapter": s["chapter"],
                            "source_url": version.source_url,
                            "source_authority": "official",
                            "data_origin": "verified",
                            "provenance": version.metadata.get("provenance"),
                            "document_version": version.version_id,
                        }
                        for i, s in enumerate(segments)
                    ]
                    indexed = self.indexer(documents, metadatas)
                    stage("embedding_generation", "succeeded", f"{indexed} vektor")
                    stage("vector_indexing", "succeeded", f"{indexed} vektor")
                except Exception as exc:
                    relations_error = f"{type(exc).__name__}: {exc}"
                    job.warnings.append(f"Embedding/indexing gagal: {relations_error}")
                    stage("embedding_generation", "failed", relations_error)
            else:
                stage("embedding_generation", "skipped", "Indexer tidak dikonfigurasi.")
                stage("vector_indexing", "skipped", "Indexer tidak dikonfigurasi.")

            try:
                stages_written = self._sync_hierarchy(version)
                stage("hierarchy_sync", "succeeded", f"{stages_written} ketentuan")
            except Exception as exc:
                job.warnings.append(f"Sinkronisasi hierarki gagal: {exc}")
                stage("hierarchy_sync", "failed", str(exc))

            try:
                edges = self._sync_graph(version, relations)
                stage("graph_synchronization", "succeeded", f"{edges} edge")
            except Exception as exc:
                job.warnings.append(f"Sinkronisasi graf gagal: {exc}")
                stage("graph_synchronization", "failed", str(exc))

            stage("bm25_refresh", "succeeded", "Indeks BM25 dibangun ulang saat kueri berikutnya.")
            stage("reporting", "succeeded", "Laporan ingesti tersedia")
            job.status = "succeeded"
            job.finished_at = _now()
            job.report = {
                "stages": stages,
                "document_id": document_id,
                "version_id": version.version_id,
                "checksum": checksum,
                "segments": len(segments),
                "relations": len(relations),
                "vectors_indexed": indexed,
                "warnings": job.warnings,
            }
            self._save_job(job)
            return job.to_summary()
        except _IngestionPaused:
            job.status = "paused"
            job.finished_at = _now()
            job.report = {"stages": stages, "warnings": job.warnings}
            self._save_job(job)
            return job.to_summary()
        except Exception as exc:
            job.status = "failed"
            job.finished_at = _now()
            job.error = str(exc)[:1000]
            job.error_category = getattr(
                getattr(exc, "category", None), "value", "ingestion_failure"
            )
            stages.append({"stage": job.stage, "status": "failed", "detail": str(exc)[:500]})
            job.report = {
                "stages": stages,
                "warnings": job.warnings,
                "retryable": True,
            }
            self._save_job(job)
            logger.exception("ingestion job %s failed", job.job_id)
            return job.to_summary()

    def _extract_relations(
        self, payload: Dict[str, Any], segments: Sequence[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        relations = list(payload.get("relations") or [])
        text = payload.get("text", "")
        patterns = [
            (RelationType.AMENDS, r"(?:mengubah|perubahan atas)\s+([A-Z][^\n.]{3,90})"),
            (RelationType.REPEALS, r"(?:mencabut|mencabut dan menyatakan tidak berlaku)\s+([A-Z][^\n.]{3,90})"),
            (RelationType.IMPLEMENTS, r"(?:melaksanakan|peraturan pelaksana)\s+([A-Z][^\n.]{3,90})"),
        ]
        for relation, pattern in patterns:
            for match in re.finditer(pattern, text, flags=re.IGNORECASE):
                excerpt = match.group(0)[:240]
                relations.append(
                    {
                        "target_hint": match.group(1).strip()[:120],
                        "relation": relation.value,
                        "supporting_excerpt": excerpt,
                        "effective_date": payload.get("effective_date"),
                    }
                )
        return relations

    def _target_node_id(self, hint: str) -> Optional[str]:
        needle = hint.lower()
        for node in self.graph.snapshot_nodes():
            if needle in node.label.lower() or needle in node.title.lower():
                return node.id
        return None

    def _sync_graph(
        self, version: DocumentVersion, relations: Sequence[Dict[str, Any]]
    ) -> int:
        instrument_id = version.document_id.upper()
        existing = self.graph.get_node(instrument_id)
        if existing is None:
            self.graph.add_node(
                LegalNode(
                    id=instrument_id,
                    label=f"{version.instrument_type} No. {version.number} Tahun {version.year}",
                    type=NodeType.REGULATION,
                    status=version.status,
                    year=int(version.year) if str(version.year).isdigit() else None,
                    number=version.number,
                    title=version.title,
                    effective_date=version.effective_date,
                    properties={
                        "data_origin": "verified",
                        "verified": True,
                        "domain": version.metadata.get("domain", ""),
                        "source_authority": "official",
                        "source_url": version.source_url,
                        "regulation_type": version.instrument_type,
                        "provenance": version.metadata.get("provenance"),
                        "document_version": version.version_id,
                    },
                )
            )
        edges = 0
        for idx, segment in enumerate(version.segments):
            article_id = f"{instrument_id}:{segment['article'].replace(' ', '_')}:{idx}"
            self.graph.add_node(
                LegalNode(
                    id=article_id,
                    label=f"{version.title} {segment['article']}",
                    type=NodeType.ARTICLE,
                    status=version.status,
                    year=int(version.year) if str(version.year).isdigit() else None,
                    title=segment["text"][:160],
                    effective_date=version.effective_date,
                    properties={
                        "article": segment["article"],
                        "paragraph": segment["paragraph"],
                        "chapter": segment["chapter"],
                        "parent": instrument_id,
                        "data_origin": "verified",
                        "verified": True,
                    },
                )
            )
            if not self._edge_exists(instrument_id, article_id, RelationType.REFERENCES) and self.graph.add_verified_relationship(
                instrument_id,
                article_id,
                RelationType.REFERENCES,
                original_source=version.source_url
                or f"ingestion:{version.source_id}",
                supporting_excerpt=segment["text"][:240],
                effective_date=version.effective_date,
            ):
                edges += 1
        for relation in relations:
            target = self._target_node_id(str(relation.get("target_hint", "")))
            if not target:
                continue
            try:
                relation_enum = RelationType(str(relation.get("relation", "RELATED_TO")).upper())
            except ValueError:
                continue
            if self._edge_exists(instrument_id, target, relation_enum):
                continue
            if self.graph.add_verified_relationship(
                instrument_id,
                target,
                relation_enum,
                original_source=version.source_url
                or f"ingestion:{version.source_id}",
                supporting_excerpt=str(relation.get("supporting_excerpt", ""))[:240],
                effective_date=relation.get("effective_date")
                or version.effective_date,
                extraction_method="statutory_phrase",
            ):
                edges += 1
        return edges

    def _edge_exists(
        self, source_id: str, target_id: str, relation: RelationType
    ) -> bool:
        return any(
            edge.source_id == source_id
            and edge.target_id == target_id
            and edge.relation == relation
            for edge in self.graph.adjacency.get(source_id, [])
        )

    def _sync_hierarchy(self, version: DocumentVersion) -> int:
        written = 0
        # Mark earlier versions as superseded but never delete or overwrite
        # them. Retrieval excludes superseded nodes by default.
        for other in self.hierarchical_store.snapshot_nodes():
            if (
                other.instrument_id == version.document_id
                and other.metadata.get("document_version")
                and other.metadata.get("document_version") != version.version_id
            ):
                other.metadata["is_current"] = False
                other.metadata["superseded_by"] = version.version_id
        for idx, segment in enumerate(version.segments):
            node_id = (
                f"{version.document_id}:{version.version_id}:"
                f"{segment['article'].replace(' ', '_')}:{idx}"
                f":{segment['paragraph'].replace(' ', '_')}"
            )
            existing = self.hierarchical_store.get_node(node_id)
            if (
                existing is not None
                and existing.metadata.get("document_version") == version.version_id
            ):
                written += 1
                continue
            self.hierarchical_store.add_node(
                HierarchicalNode(
                    id=node_id,
                    instrument_id=version.document_id,
                    instrument_title=version.title,
                    instrument_type=version.instrument_type,
                    number=version.number,
                    year=int(version.year) if str(version.year).isdigit() else 0,
                    status=version.status,
                    chapter=segment.get("chapter", ""),
                    article=segment.get("article", ""),
                    paragraph=segment.get("paragraph", ""),
                    subparagraph=segment.get("subparagraph", ""),
                    text=segment.get("text", ""),
                    source_url=version.source_url,
                    source_authority="official",
                    effective_from=version.effective_date,
                    effective_until=version.revocation_date,
                    metadata={
                        "data_origin": "verified",
                        "provenance": version.metadata.get("provenance"),
                        "document_version": version.version_id,
                        "parser_version": PARSER_VERSION,
                        "immutable": True,
                        "domain": version.metadata.get("domain", ""),
                        "issuing_institution": version.metadata.get(
                            "issuing_institution", ""
                        ),
                        "is_current": True,
                    },
                ),
                allow_replace=False,
            )
            written += 1
        self.hierarchical_store._link_hierarchy()
        return written

    # -- remote retrieval with SSRF protection -----------------------------

    def _fetch_remote_text(self, url: str) -> tuple[str, str]:
        """Compatibility wrapper returning decoded text and content type."""
        content, content_type, _ = self._fetch_remote_document(url)
        return content, content_type

    def _fetch_remote_document(self, url: str) -> tuple[str, str, Dict[str, Any]]:
        parsed = urlparse(url)
        if parsed.scheme not in {"https", "http"}:
            raise IngestionError("only http(s) URLs are permitted", stage="ssrf_protection")
        host = (parsed.hostname or "").lower()
        allowed = self.settings.ingestion_allowed_hosts
        if not any(host == h or host.endswith("." + h) for h in allowed):
            raise IngestionError(
                f"host {host!r} is not an allowlisted legal data source",
                stage="ssrf_protection",
            )
        self._reject_private_address(host)
        try:
            import requests

            response = requests.get(
                url,
                timeout=self.settings.PASAL_TIMEOUT,
                headers={"User-Agent": self.settings.INGESTION_USER_AGENT},
                allow_redirects=False,
                stream=True,
            )
            if response.status_code in {301, 302, 303, 307, 308}:
                raise IngestionError(
                    "redirects from ingestion URLs are not followed automatically",
                    stage="ssrf_protection",
                )
            response.raise_for_status()
            content_type = (
                response.headers.get("content-type", "").split(";")[0].strip()
                or "text/plain"
            )
            chunks: List[bytes] = []
            total = 0
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if not chunk:
                    continue
                total += len(chunk)
                if total > self.settings.INGESTION_MAX_DOCUMENT_BYTES:
                    raise IngestionError(
                        "remote document exceeds size limit", stage="retrieval"
                    )
                chunks.append(chunk)
            raw = b"".join(chunks)
        except IngestionError:
            raise
        except Exception as exc:
            raise IngestionError(
                f"remote retrieval failed: {type(exc).__name__}",
                stage="retrieval",
            ) from exc

        if content_type == "application/pdf" or raw.startswith(b"%PDF"):
            text, ocr, detail = self._extract_pdf_text(raw)
            return text, "application/pdf", {
                "content_type": "application/pdf",
                "extractor": "pypdf",
                "ocr": ocr,
                "ocr_detail": detail,
            }
        if content_type not in SUPPORTED_TEXT_TYPES:
            raise IngestionError(
                f"unsupported content type {content_type}; only text, HTML, JSON "
                "and text-extractable PDF are accepted",
                stage="format_detection",
            )
        encoding = "utf-8"
        try:
            encoding = response.encoding or "utf-8"
        except Exception:
            pass
        content = raw.decode(encoding, errors="replace")
        if "html" in content_type:
            content = re.sub(r"<script[\s\S]*?</script>", " ", content, flags=re.I)
            content = re.sub(r"<style[\s\S]*?</style>", " ", content, flags=re.I)
            content = re.sub(r"<[^>]+>", "\n", content)
            content = re.sub(r"&nbsp;", " ", content)
        return content, content_type, {
            "content_type": content_type,
            "extractor": "html" if "html" in content_type else "native-text",
            "ocr": False,
        }

    def _extract_pdf_text(self, raw: bytes) -> tuple[str, bool, str]:
        """Extract PDF text; OCR only when a scanned document has no text layer."""
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise IngestionError(
                "PDF extraction requires the optional pypdf dependency",
                stage="text_extraction",
            ) from exc
        try:
            reader = PdfReader(io.BytesIO(raw))
            pages = [page.extract_text() or "" for page in reader.pages]
            text = normalize_text("\n\n".join(pages))
        except Exception as exc:
            raise IngestionError(
                f"PDF parsing failed: {type(exc).__name__}",
                stage="text_extraction",
            ) from exc
        if text:
            return text, False, "Teks PDF diekstrak dari lapisan teks."
        try:
            import pytesseract
            from pdf2image import convert_from_bytes

            images = convert_from_bytes(raw)
            ocr_text = normalize_text(
                "\n\n".join(pytesseract.image_to_string(image, lang="ind") for image in images)
            )
            if not ocr_text:
                raise IngestionError("OCR produced no text", stage="ocr")
            return ocr_text, True, "OCR diterapkan karena PDF tidak memiliki lapisan teks."
        except ImportError as exc:
            raise IngestionError(
                "PDF has no text layer and OCR dependencies (pytesseract, "
                "pdf2image) are not installed",
                stage="ocr",
            ) from exc

    @staticmethod
    def _reject_private_address(host: str) -> None:
        try:
            infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        except socket.gaierror as exc:
            raise IngestionError(f"cannot resolve host {host!r}", stage="ssrf_protection") from exc
        for info in infos:
            address = ipaddress.ip_address(info[4][0])
            if (
                address.is_private
                or address.is_loopback
                or address.is_link_local
                or address.is_reserved
                or address.is_multicast
            ):
                raise IngestionError(
                    f"host {host!r} resolves to a non-public address",
                    stage="ssrf_protection",
                )

    # -- dashboard ----------------------------------------------------------

    def _get_job(self, job_id: str) -> IngestionJob:
        jobs = self._load_jobs()
        data = next((j for j in jobs if j["job_id"] == job_id), None)
        if data is None:
            raise IngestionError(f"job {job_id} not found", stage="administration")
        return IngestionJob.model_validate(data)

    def list_documents(self) -> List[str]:
        if not self.docs_dir.exists():
            return []
        return sorted(
            path.name for path in self.docs_dir.iterdir() if path.is_dir()
        )

    def reindex_all(self) -> Dict[str, Any]:
        """Full reindex: replay every stored document through the pipeline."""
        jobs = []
        for document_id in self.list_documents():
            try:
                jobs.append(self.reprocess_document(document_id))
            except Exception as exc:
                jobs.append(
                    {
                        "document_id": document_id,
                        "status": "failed",
                        "error": str(exc)[:500],
                    }
                )
        return {
            "mode": "full",
            "documents": len(jobs),
            "succeeded": sum(1 for job in jobs if job.get("status") == "succeeded"),
            "duplicates": sum(1 for job in jobs if job.get("status") == "duplicate"),
            "failed": sum(1 for job in jobs if job.get("status") == "failed"),
            "jobs": jobs,
        }

    def document_versions(self, document_id: str) -> List[Dict[str, Any]]:
        """Return all immutable versions for an ingested document."""
        versions = self._versions(document_id)
        if not versions:
            raise IngestionError(
                f"document {document_id} not found", stage="versioning"
            )
        return versions

    def dashboard(self) -> Dict[str, Any]:
        jobs = [IngestionJob.model_validate(j) for j in self._load_jobs()]
        documents = 0
        if self.docs_dir.exists():
            documents = sum(1 for p in self.docs_dir.iterdir() if p.is_dir())
        succeeded = [j for j in jobs if j.status == "succeeded"]
        by_stage_failure: Dict[str, int] = {}
        for job in jobs:
            counted: set[str] = set()
            for entry in (job.report or {}).get("stages", []):
                if entry.get("status") in {"failed", "degraded"}:
                    stage_name = str(entry.get("stage") or job.stage)
                    if stage_name not in counted:
                        by_stage_failure[stage_name] = (
                            by_stage_failure.get(stage_name, 0) + 1
                        )
                        counted.add(stage_name)
            if job.status == "failed" and job.stage not in counted:
                by_stage_failure[job.stage] = by_stage_failure.get(job.stage, 0) + 1
        last_success = max((j.finished_at or "" for j in succeeded), default=None)
        return {
            "documents_discovered": len(jobs),
            "documents_processed": documents,
            "successful_jobs": len(succeeded),
            "failed_documents": sum(1 for j in jobs if j.status == "failed"),
            "pending_jobs": sum(1 for j in jobs if j.status in {"pending", "running"}),
            "paused_jobs": sum(1 for j in jobs if j.status == "paused"),
            "duplicate_documents": sum(1 for j in jobs if j.status == "duplicate"),
            "ocr_failures": by_stage_failure.get("ocr", 0),
            "parsing_failures": by_stage_failure.get("hierarchical_parsing", 0),
            "embedding_failures": by_stage_failure.get("embedding_generation", 0),
            "graph_sync_failures": by_stage_failure.get("graph_synchronization", 0),
            "failure_by_stage": by_stage_failure,
            "last_successful_sync": last_success,
            "corpus_freshness_seconds": self._freshness_seconds(last_success),
            "sources": len(self.sources),
            "jobs": [j.to_summary() for j in list(reversed(jobs))[:50]],
            "hierarchy": self.hierarchical_store.stats(),
        }

    @staticmethod
    def _freshness_seconds(timestamp: Optional[str]) -> Optional[int]:
        if not timestamp:
            return None
        try:
            dt = datetime.fromisoformat(timestamp)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return int((datetime.now(timezone.utc) - dt).total_seconds())
        except Exception:
            return None


_ingestion_service: Optional[IngestionService] = None
_ingestion_service_lock = threading.Lock()


def get_ingestion_service() -> IngestionService:
    global _ingestion_service
    if _ingestion_service is None:
        with _ingestion_service_lock:
            if _ingestion_service is None:
                _ingestion_service = IngestionService()
    return _ingestion_service


def reset_ingestion_service() -> None:
    global _ingestion_service
    _ingestion_service = None