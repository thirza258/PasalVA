"""Persistent research history, projects and notes.

The original application had no history at all: closing the tab discarded the
question, corpus version and model configuration. This service stores each
research execution with enough context to reopen, compare and export it.

Storage is a small JSON document guarded by a re-entrant lock and written
atomically. It is deliberately not an external database: the PRD's requirement
is reproducibility, not a new infrastructure dependency.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import get_settings

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class HistoryService:
    def __init__(self, path: Optional[Path] = None):
        settings = get_settings()
        self.path = path or (
            settings.data_path(settings.HISTORY_DATA_DIR) / "history.json"
        )
        self._lock = threading.RLock()
        self._data: Optional[Dict[str, Any]] = None

    # -- persistence --------------------------------------------------------

    def _empty(self) -> Dict[str, Any]:
        return {"version": 1, "sessions": [], "projects": []}

    def _load(self) -> Dict[str, Any]:
        if self._data is not None:
            return self._data
        if self.path.exists():
            try:
                self._data = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("history file unreadable (%s); starting empty", exc)
                self._data = self._empty()
        else:
            self._data = self._empty()
        self._data.setdefault("sessions", [])
        self._data.setdefault("projects", [])
        return self._data

    def _save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(tmp, self.path)

    # -- writes -------------------------------------------------------------

    def save_execution(
        self,
        result: Dict[str, Any],
        *,
        project_id: Optional[str] = None,
        title: Optional[str] = None,
        notes: str = "",
    ) -> Dict[str, Any]:
        with self._lock:
            data = self._load()
            record = {
                "id": f"research_{uuid.uuid4().hex[:12]}",
                "created_at": _now(),
                "updated_at": _now(),
                "title": title or (result.get("query") or "Riset hukum")[:120],
                "query": result.get("query"),
                "answer": result.get("answer"),
                "execution_id": result.get("execution_id"),
                "research_date": result.get("research_date"),
                "research_depth": result.get("research_depth"),
                "jurisdiction": result.get("jurisdiction"),
                "corpus_version": result.get("corpus_version"),
                "configuration": result.get("configuration"),
                "source_references": [
                    {
                        "doc_id": s.get("doc_id"),
                        "citation": s.get("citation"),
                        "status": s.get("status"),
                    }
                    for s in result.get("sources", [])
                ],
                "verification": result.get("verification"),
                "temporal_verification": result.get("temporal_verification"),
                "assessment": result.get("assessment"),
                "citation_validation": result.get("citation_validation"),
                "guardrails": result.get("guardrails"),
                "sections": result.get("sections"),
                "pipeline": {
                    "execution_id": (result.get("pipeline") or {}).get("execution_id"),
                    "elapsed_ms": (result.get("pipeline") or {}).get("elapsed_ms"),
                    "stages": [
                        {
                            "stage": s.get("stage"),
                            "label": s.get("label"),
                            "status": s.get("status"),
                            "duration_ms": s.get("duration_ms"),
                        }
                        for s in (result.get("pipeline") or {}).get("stages", [])
                    ],
                },
                "project_id": project_id,
                "notes": notes,
                "snapshot": copy.deepcopy(result),
            }
            data["sessions"].append(record)
            # Bound the store so a long-running deployment does not grow
            # without limit; snapshots are the expensive part.
            if len(data["sessions"]) > 500:
                data["sessions"] = data["sessions"][-500:]
            self._save()
            return self._summary(record)

    def update_session(
        self,
        session_id: str,
        *,
        title: Optional[str] = None,
        notes: Optional[str] = None,
        project_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        with self._lock:
            data = self._load()
            for session in data["sessions"]:
                if session["id"] != session_id:
                    continue
                if title is not None:
                    session["title"] = title[:160]
                if notes is not None:
                    session["notes"] = notes[:4000]
                if project_id is not None:
                    session["project_id"] = project_id
                session["updated_at"] = _now()
                self._save()
                return self._summary(session)
            return None

    def delete_session(self, session_id: str) -> bool:
        with self._lock:
            data = self._load()
            remaining = [s for s in data["sessions"] if s["id"] != session_id]
            if len(remaining) == len(data["sessions"]):
                return False
            data["sessions"] = remaining
            self._save()
            return True

    def create_project(self, name: str) -> Dict[str, Any]:
        with self._lock:
            data = self._load()
            project = {
                "id": f"project_{uuid.uuid4().hex[:10]}",
                "name": name.strip()[:120],
                "created_at": _now(),
            }
            data["projects"].append(project)
            self._save()
            return project

    # -- reads --------------------------------------------------------------

    def _summary(self, session: Dict[str, Any]) -> Dict[str, Any]:
        return {
            key: value
            for key, value in session.items()
            if key != "snapshot"
        }

    def list_sessions(
        self,
        *,
        query: Optional[str] = None,
        project_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        with self._lock:
            data = self._load()
            sessions = list(reversed(data["sessions"]))
        if query:
            needle = query.lower()
            sessions = [
                s
                for s in sessions
                if needle in str(s.get("query", "")).lower()
                or needle in str(s.get("title", "")).lower()
                or needle in str(s.get("notes", "")).lower()
            ]
        if project_id:
            sessions = [s for s in sessions if s.get("project_id") == project_id]
        return [self._summary(s) for s in sessions[: max(1, min(limit, 200))]]

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            data = self._load()
            for session in data["sessions"]:
                if session["id"] == session_id:
                    return copy.deepcopy(session)
        return None

    def list_projects(self) -> List[Dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._load()["projects"])

    def compare(self, left_id: str, right_id: str) -> Optional[Dict[str, Any]]:
        left = self.get_session(left_id)
        right = self.get_session(right_id)
        if not left or not right:
            return None

        def stage_map(session: Dict[str, Any]) -> Dict[str, str]:
            return {
                s.get("stage"): s.get("status")
                for s in (session.get("pipeline") or {}).get("stages", [])
            }

        left_sources = {s.get("doc_id") for s in left.get("source_references", [])}
        right_sources = {s.get("doc_id") for s in right.get("source_references", [])}
        return {
            "left": self._summary(left),
            "right": self._summary(right),
            "comparison": {
                "same_query": left.get("query") == right.get("query"),
                "corpus_version": {
                    "left": left.get("corpus_version"),
                    "right": right.get("corpus_version"),
                },
                "model_configuration": {
                    "left": left.get("configuration"),
                    "right": right.get("configuration"),
                },
                "sources_only_left": sorted(s for s in left_sources - right_sources if s),
                "sources_only_right": sorted(s for s in right_sources - left_sources if s),
                "shared_sources": sorted(s for s in left_sources & right_sources if s),
                "stage_status": {
                    "left": stage_map(left),
                    "right": stage_map(right),
                },
                "answer_chars": {
                    "left": len(left.get("answer") or ""),
                    "right": len(right.get("answer") or ""),
                },
            },
        }

    def export_markdown(self, session_id: str) -> Optional[str]:
        session = self.get_session(session_id)
        if not session:
            return None
        lines = [
            f"# {session.get('title')}",
            "",
            f"- Pertanyaan: {session.get('query')}",
            f"- Tanggal penelitian: {session.get('research_date')}",
            f"- Kedalaman: {session.get('research_depth')}",
            f"- Corpus: {session.get('corpus_version')}",
            f"- Dibuat: {session.get('created_at')}",
            f"- Execution ID: {session.get('execution_id')}",
            "",
            "## Jawaban",
            session.get("answer") or "",
            "",
            "## Sumber",
        ]
        lines.extend(
            f"- {s.get('citation')}" for s in session.get("source_references", [])
        )
        lines.extend(
            [
                "",
                "## Catatan",
                session.get("notes") or "-",
                "",
                "## Disclaimer",
                "Alat riset hukum; bukan pengganti nasihat hukum profesional.",
            ]
        )
        return "\n".join(lines)


_history_service: Optional[HistoryService] = None
_history_service_lock = threading.Lock()


def get_history_service() -> HistoryService:
    global _history_service
    if _history_service is None:
        with _history_service_lock:
            if _history_service is None:
                _history_service = HistoryService()
    return _history_service


def reset_history_service() -> None:
    global _history_service
    _history_service = None