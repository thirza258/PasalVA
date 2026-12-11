"""Persistent legal research history endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from services.history_service import get_history_service

router = APIRouter(tags=["research-history"])


class HistoryUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=160)
    notes: Optional[str] = Field(default=None, max_length=4000)
    project_id: Optional[str] = None


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)


@router.get("")
def list_history(
    q: Optional[str] = Query(default=None, max_length=300),
    project_id: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
):
    return {
        "sessions": get_history_service().list_sessions(
            query=q, project_id=project_id, limit=limit
        ),
        "projects": get_history_service().list_projects(),
    }


@router.get("/projects")
def list_projects():
    return {"projects": get_history_service().list_projects()}


@router.post("/projects")
def create_project(request: ProjectCreate):
    return get_history_service().create_project(request.name)


@router.get("/compare")
def compare_sessions(left: str, right: str):
    comparison = get_history_service().compare(left, right)
    if comparison is None:
        raise HTTPException(status_code=404, detail="One or both sessions were not found")
    return comparison


@router.get("/{session_id}")
def get_history(session_id: str):
    session = get_history_service().get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Research session not found")
    return session


@router.patch("/{session_id}")
def update_history(session_id: str, request: HistoryUpdate):
    session = get_history_service().update_session(
        session_id,
        title=request.title,
        notes=request.notes,
        project_id=request.project_id,
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Research session not found")
    return session


@router.delete("/{session_id}")
def delete_history(session_id: str):
    if not get_history_service().delete_session(session_id):
        raise HTTPException(status_code=404, detail="Research session not found")
    return {"deleted": True, "session_id": session_id}


@router.get("/{session_id}/export")
def export_history(session_id: str, format: str = Query(default="markdown")):
    markdown = get_history_service().export_markdown(session_id)
    if markdown is None:
        raise HTTPException(status_code=404, detail="Research session not found")
    if format not in {"markdown", "md"}:
        raise HTTPException(
            status_code=422,
            detail="Only markdown export is served by this endpoint; PDF is rendered client-side.",
        )
    return PlainTextResponse(
        markdown,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{session_id}.md"'
        },
    )