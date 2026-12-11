"""Administrative endpoints: ingestion, provider tests and operations.

Every route is protected by ``require_admin``. Reads that are safe for the
public workbench live under ``/legal``; source configuration and ingestion
mutations live here.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from core.security import admin_audit_log, require_admin
from services.ingestion_service import IngestionService, get_ingestion_service
from services.model_registry import get_model_registry

logger = logging.getLogger(__name__)

router = APIRouter(
    tags=["administrator"],
    dependencies=[Depends(require_admin)],
)


class IngestTextRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=300)
    text: str = Field(..., min_length=10, max_length=20_000_000)
    source_id: str = Field(default="manual_upload", max_length=80)
    instrument_type: str = Field(default="UU", max_length=40)
    number: str = Field(default="", max_length=80)
    year: Any = None
    status: str = Field(default="berlaku", pattern="^(berlaku|diubah|dicabut)$")
    source_url: str = Field(default="", max_length=2000)
    publication_date: Optional[str] = None
    effective_date: Optional[str] = None
    revocation_date: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    relations: List[Dict[str, Any]] = Field(default_factory=list, max_length=200)
    mode: str = Field(default="incremental", pattern="^(incremental|full)$")


class IngestUrlRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=2000)
    source_id: str = Field(default="peraturan_go_id", max_length=80)
    title: str = Field(default="", max_length=300)
    instrument_type: str = Field(default="UU", max_length=40)
    number: str = Field(default="", max_length=80)
    year: Any = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("url")
    @classmethod
    def _https_only(cls, value: str) -> str:
        if not value.lower().startswith(("https://", "http://")):
            raise ValueError("url must be http(s)")
        return value


class ModelTestRequest(BaseModel):
    role: str = Field(default="adjudicator", max_length=40)


class CostEstimateRequest(BaseModel):
    role: str = Field(default="adjudicator", max_length=40)
    input_tokens: int = Field(default=0, ge=0, le=10_000_000)
    output_tokens: int = Field(default=0, ge=0, le=10_000_000)


def _service_with_indexer() -> IngestionService:
    service = get_ingestion_service()
    if service.indexer is None:
        try:
            from core.deps import get_pipeline

            pipeline = get_pipeline()
            retrieval = getattr(pipeline, "retrieval", None)
            index_documents = getattr(retrieval, "index_documents", None)
            if index_documents is None:
                raise AttributeError("pipeline retrieval has no index_documents")
            service.indexer = index_documents
        except Exception as exc:
            logger.info(
                "dense indexer unavailable during ingestion setup (%s); "
                "hierarchy and graph synchronization remain active",
                exc,
            )
    return service


@router.get("/audit")
def audit_log(limit: int = Query(default=100, ge=1, le=500)):
    return {"entries": admin_audit_log.recent(limit=limit)}


@router.get("/ingestion/dashboard")
def ingestion_dashboard():
    return _service_with_indexer().dashboard()


@router.get("/ingestion/sources")
def ingestion_sources():
    service = _service_with_indexer()
    return {"sources": service.list_sources()}


@router.post("/ingestion/sources/{source_id}/discover")
def discover_source(source_id: str):
    try:
        return _service_with_indexer().discover_source(source_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/ingestion/jobs")
def list_jobs():
    return {"jobs": _service_with_indexer().dashboard().get("jobs", [])}


@router.post("/ingestion/reindex")
def full_reindex():
    try:
        return _service_with_indexer().reindex_all()
    except Exception as exc:
        logger.exception("full reindex failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/ingestion/documents")
def ingest_text(request: IngestTextRequest):
    try:
        return _service_with_indexer().ingest_text(**request.model_dump())
    except Exception as exc:
        logger.exception("ingestion failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/ingestion/documents/from-url")
def ingest_url(request: IngestUrlRequest):
    try:
        return _service_with_indexer().ingest_url(**request.model_dump())
    except Exception as exc:
        logger.exception("URL ingestion failed")
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/ingestion/jobs/{job_id}/retry")
def retry_job(job_id: str):
    try:
        return _service_with_indexer().retry_job(job_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/ingestion/jobs/{job_id}/pause")
def pause_job(job_id: str):
    try:
        return _service_with_indexer().pause_job(job_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/ingestion/jobs/{job_id}/resume")
def resume_job(job_id: str):
    try:
        return _service_with_indexer().resume_job(job_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/ingestion/documents/{document_id}/versions")
def document_versions(document_id: str):
    try:
        return {
            "document_id": document_id,
            "versions": _service_with_indexer().document_versions(document_id),
        }
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/ingestion/documents/{document_id}/reprocess")
def reprocess_document(document_id: str):
    try:
        return _service_with_indexer().reprocess_document(document_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/models/test")
def test_model(role: str = Query(default="adjudicator", max_length=40)):
    return get_model_registry().test_connectivity(role)


@router.post("/models/test")
def test_model_post(request: ModelTestRequest):
    return get_model_registry().test_connectivity(request.role)


@router.post("/models/cost-estimate")
def estimate_cost(request: CostEstimateRequest):
    registry = get_model_registry()
    config = registry.role(request.role)
    if config is None:
        raise HTTPException(status_code=404, detail="Unknown model role")
    return registry.estimate_cost(
        request.role, request.input_tokens, request.output_tokens
    )


@router.get("/models")
def admin_models():
    return get_model_registry().snapshot()